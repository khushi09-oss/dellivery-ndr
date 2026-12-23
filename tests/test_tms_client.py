"""TMS client behaviour against a fake TMS that mirrors the sandbox's real responses."""
import json
import uuid

import httpx2
import pytest

from app.tms import TMS, TMSRejected, TMSUnavailable

BASE = "https://tms.test"
SHIPMENT = {
    "awb": "DLV1", "status": "REATTEMPT_SCHEDULED", "next_attempt": {"date": "2026-12-22", "slot": "evening"},
    "address": {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"},
    "payment_mode": "COD", "payment_link": None, "opted_out": False,
}


def error(status, code, message="x", headers=None):
    return httpx2.Response(status, json={"error": {"code": code, "message": message}}, headers=headers)


class FakeTMS:
    """Replays scripted responses and records every request it receives."""

    def __init__(self, *responses):
        self.script = list(responses)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request):
        assert request.headers["Authorization"] == f"Bearer {self.key}"
        self.requests.append(request)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def make(*responses, sleeps=None):
    fake = FakeTMS(*responses)
    fake.key = "key-" + uuid.uuid4().hex  # fresh key: its own rate-limit bucket
    slept = sleeps if sleeps is not None else []
    tms = TMS(BASE, fake.key, transport=httpx2.MockTransport(fake), sleep=slept.append)
    return tms, fake, slept


def test_server_error_is_retried_until_success():
    tms, fake, slept = make(error(500, "INTERNAL"), error(500, "INTERNAL"), httpx2.Response(200, json=SHIPMENT))
    assert tms.get_shipment("DLV1") == SHIPMENT
    assert len(fake.requests) == 3
    assert len(slept) == 2 and all(s > 0 for s in slept)


def test_timeout_is_retried():
    tms, fake, _ = make(httpx2.ReadTimeout("slow"), httpx2.Response(200, json=SHIPMENT))
    assert tms.get_shipment("DLV1") == SHIPMENT
    assert len(fake.requests) == 2


def test_gives_up_after_five_attempts():
    tms, fake, _ = make(*[error(500, "INTERNAL")] * 6)
    with pytest.raises(TMSUnavailable):
        tms.get_shipment("DLV1")
    assert len(fake.requests) == 5


def test_rate_limited_response_waits_retry_after():
    tms, fake, slept = make(error(429, "RATE_LIMITED", headers={"Retry-After": "7"}), httpx2.Response(200, json=SHIPMENT))
    assert tms.get_shipment("DLV1") == SHIPMENT
    assert slept == [7]


def test_stops_waiting_when_wait_budget_is_spent():
    limited = error(429, "RATE_LIMITED", headers={"Retry-After": "40"})
    tms, fake, slept = make(limited, limited, limited, limited)
    with pytest.raises(TMSUnavailable):
        tms.get_shipment("DLV1")
    assert sum(slept) <= 90  # never blocks a chat reply longer than the budget


def test_client_error_is_not_retried():
    tms, fake, _ = make(error(422, "BAD_DATE", "date must be between 2026-12-21 and 2026-12-24"))
    with pytest.raises(TMSRejected) as e:
        tms.reattempt("DLV1", "2026-12-25", "evening", idempotency_key="k1")
    assert e.value.code == "BAD_DATE"
    assert len(fake.requests) == 1


def test_write_retries_resend_the_same_idempotency_key_and_body():
    tms, fake, _ = make(error(500, "INTERNAL"), httpx2.Response(200, json=SHIPMENT))
    assert tms.reattempt("DLV1", "2026-12-22", "evening", idempotency_key="act-42") == SHIPMENT
    first, second = fake.requests
    assert first.url.path == "/v1/shipments/DLV1/reattempt"
    assert first.headers["Idempotency-Key"] == second.headers["Idempotency-Key"] == "act-42"
    assert json.loads(first.content) == json.loads(second.content) == {"date": "2026-12-22", "slot": "evening"}


@pytest.mark.parametrize("call, path, body", [
    (lambda t: t.update_address("A1", "Flat 7C, Neel Kamal Society", "Axis Bank ATM", "Pune", "411021", idempotency_key="k"),
     "/v1/shipments/A1/address", {"line1": "Flat 7C, Neel Kamal Society", "landmark": "Axis Bank ATM", "city": "Pune", "pincode": "411021"}),
    (lambda t: t.switch_to_prepaid("A1", idempotency_key="k"), "/v1/shipments/A1/payment-mode", {"mode": "prepaid"}),
    (lambda t: t.rto("A1", "customer says not ordered", idempotency_key="k"), "/v1/shipments/A1/rto", {"reason": "customer says not ordered"}),
    (lambda t: t.opt_out("A1", idempotency_key="k"), "/v1/shipments/A1/opt-out", {}),
])
def test_each_write_posts_documented_body_with_key(call, path, body):
    tms, fake, _ = make(httpx2.Response(200, json=SHIPMENT))
    call(tms)
    (req,) = fake.requests
    assert (req.method, req.url.path, json.loads(req.content)) == ("POST", path, body)
    assert req.headers["Idempotency-Key"] == "k"


def test_iter_ndrs_reads_every_page_until_next_page_is_null():
    page = lambda items, nxt: httpx2.Response(200, json={"data": items, "page": 1, "per_page": 50, "total": 3, "next_page": nxt})
    tms, fake, _ = make(page([{"ndr_id": "N1"}, {"ndr_id": "N2"}], 2), error(500, "INTERNAL"), page([{"ndr_id": "N3"}], None))
    assert [n["ndr_id"] for n in tms.iter_ndrs()] == ["N1", "N2", "N3"]
    assert [r.url.params["page"] for r in fake.requests] == ["1", "2", "2"]
    assert all(r.url.params["per_page"] == "50" and r.url.params["status"] == "open" for r in fake.requests)


def test_get_ndr_returns_none_for_unknown_awb():
    tms, _, _ = make(httpx2.Response(200, json={"data": [], "page": 1, "per_page": 50, "total": 0, "next_page": None}))
    assert tms.get_ndr("NOPE") is None


def test_pincode_check_returns_serviceability():
    body = {"pincode": "999999", "valid": True, "serviceable": False}
    tms, fake, _ = make(httpx2.Response(200, json=body))
    assert tms.check_pincode("999999") == body
    assert fake.requests[0].url.path == "/v1/pincodes/999999"


def test_stops_before_calling_once_the_reply_deadline_has_passed():
    import time

    fake = FakeTMS(httpx2.Response(200, json=SHIPMENT))
    fake.key = "key-" + uuid.uuid4().hex
    tms = TMS(BASE, fake.key, transport=httpx2.MockTransport(fake), sleep=lambda s: None, deadline=time.monotonic() - 1)
    with pytest.raises(TMSUnavailable):
        tms.get_shipment("DLV1")
    assert fake.requests == []
