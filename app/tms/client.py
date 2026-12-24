"""Client for the Dellivery TMS: retries, rate limit and idempotent writes."""
import random
import time

import httpx2

from app import db
from app.tms.ratelimit import take_slot

MAX_ATTEMPTS = 5  # tries per call when the TMS errors or times out
WAIT_BUDGET_SECONDS = 90  # most a single call may spend waiting, so a chat reply is never stuck for long
PER_PAGE = 50


class TMSRejected(Exception):
    """The TMS refused the request (4xx). Sending it again will not help."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


class TMSUnavailable(Exception):
    """No answer after retries. For a write, the outcome is unknown: check the shipment."""


class TMS:
    def __init__(self, base_url: str, api_key: str, *, transport: httpx2.BaseTransport | None = None, sleep=time.sleep,
                 deadline: float | None = None):
        self._key = api_key
        self._sleep = sleep
        self._deadline = deadline  # time.monotonic() value after which no new attempt starts
        self._http = httpx2.Client(base_url=base_url, transport=transport, timeout=httpx2.Timeout(15.0, connect=5.0))

    # Reads

    def ndr_page(self, page: int, status: str = "open") -> dict:
        """One page of the feed. The TMS lists oldest first, so new NDRs are on the last page (probed 24 Dec 2026)."""
        return self._request("GET", "/v1/ndr", params={"status": status, "page": page, "per_page": PER_PAGE})

    def get_ndr(self, awb: str) -> dict | None:
        data = self._request("GET", "/v1/ndr", params={"awb": awb})["data"]
        return data[0] if data else None

    def get_shipment(self, awb: str) -> dict:
        return self._request("GET", f"/v1/shipments/{awb}")

    def check_pincode(self, pincode: str) -> dict:
        return self._request("GET", f"/v1/pincodes/{pincode}")

    # Writes: the caller must pass the stored action id as the idempotency key, and reuse it on retry.

    def reattempt(self, awb, date, slot, *, idempotency_key):
        return self._write(awb, "reattempt", {"date": date, "slot": slot}, idempotency_key)

    def update_address(self, awb, line1, landmark, city, pincode, *, idempotency_key):
        body = {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}
        return self._write(awb, "address", body, idempotency_key)

    def switch_to_prepaid(self, awb, *, idempotency_key):
        return self._write(awb, "payment-mode", {"mode": "prepaid"}, idempotency_key)

    def rto(self, awb, reason, *, idempotency_key):
        return self._write(awb, "rto", {"reason": reason}, idempotency_key)

    def opt_out(self, awb, *, idempotency_key):
        return self._write(awb, "opt-out", {}, idempotency_key)

    def create_sandbox_ndr(self, reason_code, language, customer_name, *, idempotency_key):
        """Sandbox only: a fresh failed delivery, for the demo. Returns the NDR."""
        body = {"reason_code": reason_code, "language": language, "customer_name": customer_name}
        return self._request("POST", "/v1/sandbox/ndr", json=body, idempotency_key=idempotency_key)

    def _write(self, awb, action, body, idempotency_key):
        return self._request("POST", f"/v1/shipments/{awb}/{action}", json=body, idempotency_key=idempotency_key)

    # Transport

    def _request(self, method, path, *, params=None, json=None, idempotency_key=None):
        headers = {"Authorization": f"Bearer {self._key}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        waited, failures = 0.0, 0
        while True:
            if self._deadline is not None and time.monotonic() >= self._deadline:
                raise TMSUnavailable(f"{method} {path}: reply deadline reached")
            waited = self._wait_for_slot(waited)
            try:
                r = self._http.request(method, path, params=params, json=json, headers=headers)
            except httpx2.TransportError:  # timeouts and dropped connections
                r = None
            if r is not None and r.is_success:
                return r.json()
            if r is not None and r.status_code == 429:
                pause = _retry_after(r)
            elif r is None or r.status_code >= 500:
                failures += 1
                if failures >= MAX_ATTEMPTS:
                    raise TMSUnavailable(f"{method} {path}: no answer after {failures} attempts")
                pause = min(0.5 * 2**failures, 8) * random.uniform(0.5, 1)  # backoff with jitter
            else:
                err = _error_body(r)
                raise TMSRejected(r.status_code, err.get("code", "UNKNOWN"), err.get("message", ""))
            waited = self._pause(pause, waited)

    def _wait_for_slot(self, waited: float) -> float:
        while True:
            with db.connect() as conn:
                wait = take_slot(conn, self._key)
            if not wait:
                return waited
            waited = self._pause(wait, waited)

    def _pause(self, seconds: float, waited: float) -> float:
        if waited + seconds > WAIT_BUDGET_SECONDS:
            raise TMSUnavailable(f"would wait over {WAIT_BUDGET_SECONDS}s")
        if self._deadline is not None and time.monotonic() + seconds > self._deadline:
            raise TMSUnavailable("waiting would pass the reply deadline")
        self._sleep(seconds)
        return waited + seconds


def _retry_after(r: httpx2.Response) -> float:
    try:
        return max(float(r.headers.get("Retry-After", 1)), 0.0)
    except ValueError:  # an HTTP date instead of seconds: wait a moment and let the limiter pace us
        return 1.0


def _error_body(r: httpx2.Response) -> dict:
    try:
        return r.json().get("error") or {}
    except ValueError:
        return {}
