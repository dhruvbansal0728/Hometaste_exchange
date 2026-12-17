from fastapi import HTTPException
from backend.ledger import *
from backend.models import User, uid
from .test_checkout import Flow


class Ledger(Flow):
    def delivered(self):
        key = self.order()
        for status in ("ACKNOWLEDGED", "READY", "DELIVERED", "DELIVERED"):
            self.call(advance, self.host, Move(id=key, status=status))
        return key

    def restore(self, key, food, fee=0):
        body = ReturnFunds(id=key, event=uid(), food=food, fee=fee)
        return self.call(refund, self.ops, body, uid())

    def test_cumulative(self):
        a, b = self.delivered(), self.delivered()
        for amount in (9, 9, 19, 201):
            self.restore(a, amount)
        self.restore(b, 238)
        self.assertEqual(self.call(balance, a), self.call(balance, b))
        self.assertEqual(self.call(balance, a), 588)
        self.assertIn("588,588,0", self.call(export, self.ops))

    def test_duplicate_and_fee(self):
        key = self.delivered()
        self.assertEqual(self.call(balance, key), 600)
        self.restore(key, 0, 2500)
        self.assertEqual(self.call(balance, key), 600)
        body = ReturnFunds(id=key, event=uid(), food=6000, fee=0)
        first = self.call(refund, self.ops, body, "refund")
        for token in ["refund", "second"]:
            self.assertEqual(first, self.call(refund, self.ops, body, token))
        self.assertEqual(self.call(balance, key), 300)
        body.food = 20
        with self.assertRaisesRegex(HTTPException, "IDEMPOTENCY_CONFLICT"):
            self.call(refund, self.ops, body, "refund")
        with self.assertRaisesRegex(HTTPException, "INVALID_REFUND"):
            self.restore(key, 6001)

    def test_closed(self):
        key = self.delivered()
        s = self.call(statements, self.source)[0]
        self.assertEqual(len(s["entries"]), 1)
        for status in ("RECONCILED", "APPROVED"):
            self.call(settle, self.ops, Settle(id=s["id"], status=status))
        self.restore(key, 12000)
        old, new = self.call(statements, self.source)
        self.assertEqual(old["entries"], s["entries"])
        self.assertEqual((old["status"],new["status"],new["total"]), ("APPROVED","DRAFT",-600))
        with self.assertRaises(HTTPException):
            self.call(settle, self.ops, Settle(id=s["id"], status="APPROVED"))

    def test_unfulfilled_and_foreign(self):
        key = self.order()
        self.assertEqual(self.call(balance, key), 0)
        with self.assertRaises(HTTPException):
            self.restore(key, 5)
        from backend.db import save
        other = self.call(save, User(name="Other", role="host"))
        with self.assertRaises(HTTPException):
            self.call(advance, other, Move(id=key, status="ACKNOWLEDGED"))
