"""A stateful stand-in for the Dellivery TMS sandbox, shaped like its real responses (see docs/design.md)."""
import json
import uuid
from datetime import date, timedelta

import httpx2

BASE = "https://tms.test"


def _error(status, code, message="x"):
    return httpx2.Response(status, json={"error": {"code": code, "message": message}})


class FakeTMS:
    def __init__(self, today=date(2026, 12, 21)):
        self.key = "grader-key-" + uuid.uuid4().hex
        self.today = today
        self.ndrs: dict[str, dict] = {}
        self.shipments: dict[str, dict] = {}
        self.applied: list[tuple[str, str, dict]] = []  # writes that changed a shipment
        self.answers: dict[str, httpx2.Response] = {}  # idempotency key -> first answer
        self.lose_write_responses = 0  # apply the write, then answer 500 (lost response)
        self.fail_writes = 0  # answer 500 without applying
        self.fail_reads = 0
        self.requests: list[httpx2.Request] = []

    def add_ndr(self, reason="CUSTOMER_NOT_REACHABLE", language=None, name="Kavya Sharma", phone="9167021521"):
        awb = "DLVT" + uuid.uuid4().hex[:8].upper()
        address = {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"}
        self.ndrs[awb] = {
            "ndr_id": "NDRT" + uuid.uuid4().hex[:8].upper(), "awb": awb, "brand": "Wakefit", "reason_code": reason,
            "courier_remark": "Phone switched off, no answer at door", "attempt_no": 1,
            "attempted_at": "2026-12-21T04:30:00.000Z", "payment_mode": "COD", "cod_amount": 399,
            "customer": {"name": name, "phone": phone, "preferred_language": language},
            "address": address, "items": [{"sku": "SKU8413", "name": "Kurta", "qty": 1}],
        }
        self.shipments[awb] = {
            "awb": awb, "brand": "Wakefit", "status": "NDR", "payment_mode": "COD", "cod_amount": 399,
            "address": address, "next_attempt": None, "opted_out": False,
            "timeline": [{"at": "2026-12-21T04:30:00.000Z", "event": "DELIVERY_FAILED", "detail": reason}],
        }
        return awb

    def transport(self):
        return httpx2.MockTransport(self._handle)

    def _handle(self, request: httpx2.Request):
        assert request.headers["Authorization"] == f"Bearer {self.key}"
        self.requests.append(request)
        path = request.url.path
        if request.method == "GET":
            if self.fail_reads:
                self.fail_reads -= 1
                return _error(500, "INTERNAL", "Upstream timeout")
            if path == "/v1/ndr":
                awb = request.url.params.get("awb")
                data = [self.ndrs[awb]] if awb in self.ndrs else []
                return httpx2.Response(200, json={"data": data, "page": 1, "per_page": 50, "total": len(data), "next_page": None})
            if path.startswith("/v1/shipments/"):
                awb = path.rsplit("/", 1)[1]
                return httpx2.Response(200, json=self.shipments[awb]) if awb in self.shipments else _error(404, "NOT_FOUND")
        if request.method == "POST" and path.startswith("/v1/shipments/"):
            return self._write(request, path)
        return _error(404, "NOT_FOUND")

    def _write(self, request, path):
        if self.fail_writes:
            self.fail_writes -= 1
            return _error(500, "INTERNAL", "Upstream timeout")
        key = request.headers.get("Idempotency-Key")
        if key in self.answers:
            answer = self.answers[key]
        else:
            _, _, _, awb, action = path.split("/")
            body = json.loads(request.content)
            answer = self._apply(awb, action, body)
            if key:
                self.answers[key] = answer
        if self.lose_write_responses:
            self.lose_write_responses -= 1
            return _error(500, "INTERNAL", "Upstream timeout")
        return answer

    def _apply(self, awb, action, body):
        shipment = self.shipments[awb]
        if action == "reattempt":
            day = date.fromisoformat(body["date"])
            if not self.today <= day <= self.today + timedelta(days=3) or day.weekday() == 6:
                return _error(422, "BAD_DATE", f"date must be between {self.today} and {self.today + timedelta(days=3)}")
            if body["slot"] not in ("morning", "afternoon", "evening"):
                return _error(422, "BAD_SLOT", "slot must be morning, afternoon or evening")
            shipment["status"] = "REATTEMPT_SCHEDULED"
            shipment["next_attempt"] = {"date": body["date"], "slot": body["slot"]}
            shipment["timeline"].append({"at": "2026-12-21T05:00:00.000Z", "event": "REATTEMPT_SCHEDULED",
                                         "detail": f"{body['date']} {body['slot']}"})
        self.applied.append((awb, action, body))
        return httpx2.Response(200, json={k: v for k, v in shipment.items() if k != "timeline"} | {"payment_link": None})
