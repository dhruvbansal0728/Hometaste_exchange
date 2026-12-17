from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from fastapi import HTTPException

from backend.checkout import quote, reserve, pay, tick, cancel, resolve
from backend.contracts import Target, Payment, Resolution
from .base import *


class Flow(Case):
    def call(self, fn, *args):
        with transaction() as db:
            return fn(db, *args)

    def hold(self, user=None, launch=None):
        user = user or self.a
        q = self.call(quote, user, (launch or self.live).id)
        return self.call(reserve, user, Target(id=q["id"]), uid())["id"]

    def order(self, outcome="SUCCESS"):
        return self.call(pay, self.a, Payment(id=self.hold(), outcome=outcome), uid())["id"]

    def age(self, hold=None):
        with transaction() as db:
            h = db.get(Hold, hold) if hold else all_rows(db, Hold)[0]
            h.expires = now()-timedelta(seconds=10)


class Checkout(Flow):
    def race(self, pilot=False, slot=False):
        l = self.pilot if pilot else self.live
        with transaction() as db:
            item = db.get(Launch, l.id)
            if pilot:
                item.status, item.budget = "OPEN", 6500
            elif slot:
                db.get(Slot, l.slot).capacity = 1
            else:
                item.stock = 1
        def attempt(user):
            try:
                self.hold(user, l)
                return "ok"
            except HTTPException as e:
                return e.detail
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(attempt, [self.a, self.b, self.c]))
        self.assertCountEqual(results, ["ok"]+["BUDGET_EXCEEDED" if pilot else "CAPACITY_UNAVAILABLE"]*2)
        with transaction() as db:
            self.assertEqual(db.get(Launch, l.id).used, 1)
            self.assertEqual(db.get(Slot, l.slot).used, 1)
            self.assertEqual(db.get(Launch, l.id).spent, 6500 if pilot else 0)

    def test_last_portion(self):
        self.race()

    def test_shared_slot_rollback(self):
        self.race(slot=True)

    def test_pilot_cap(self):
        self.race(pilot=True)

    def test_expiry_without_worker(self):
        h = self.hold()
        self.age(h)
        with self.assertRaisesRegex(HTTPException, "HOLD_EXPIRED"):
            self.call(pay, self.a, Payment(id=h, outcome="SUCCESS"), uid())

    def test_delayed_race(self):
        with transaction() as db:
            db.get(Launch, self.live.id).stock = 1
        order = self.order("DELAYED")
        self.age()
        with ThreadPoolExecutor(2) as pool:
            worker = pool.submit(self.call, tick)
            try:
                self.hold(self.b)
                expected = "REVERSED"
            except HTTPException as exc:
                self.assertEqual(exc.detail, "CAPACITY_UNAVAILABLE")
                expected = "SUCCESS"
            worker.result()
        with transaction() as db:
            self.assertEqual(db.get(Order, order).payment, expected)
            self.assertEqual(db.get(Launch, self.live.id).used, 1)

    def test_unknown_and_failure(self):
        self.order("FAILURE")
        oid = self.order("UNKNOWN")
        self.call(resolve, self.a, Resolution(id=oid, outcome="SUCCESS"), uid())
        with self.assertRaises(HTTPException):
            self.call(cancel, self.b, oid)
        self.call(cancel, self.a, oid)
        with transaction() as db:
            self.assertEqual(db.get(Slot, self.live.slot).used, 0)

    def test_missing_price(self):
        for field in ("tax", "fee"):
            with transaction() as db:
                item = db.get(Launch, self.live.id)
                item.tax = 0
                setattr(item, field, None)
            with self.assertRaisesRegex(HTTPException, "PRICING_INCOMPLETE"):
                self.call(quote, self.a, self.live.id)

    def test_idempotency(self):
        q = Target(id=self.call(quote, self.a, self.live.id)["id"])
        h = self.call(reserve, self.a, q, "same")
        self.assertEqual(h, self.call(reserve, self.a, q, "same"))
        p = Payment(id=h["id"], outcome="SUCCESS")
        self.assertEqual(self.call(pay, self.a, p, "k"), self.call(pay, self.a, p, "k"))
        p.outcome = "FAILURE"
        with self.assertRaisesRegex(HTTPException, "IDEMPOTENCY_CONFLICT"):
            self.call(pay, self.a, p, "k")

    def test_late_success_reacquires_or_reverses(self):
        with transaction() as db:
            db.get(Launch, self.live.id).stock = 1
        delayed = self.order("DELAYED")
        self.age()
        self.hold(self.b)
        self.call(tick)
        with transaction() as db:
            self.assertEqual(db.get(Order, delayed).payment, "REVERSED")
            self.assertEqual(db.get(Slot, self.live.slot).used, 1)
            other = all_rows(db, Hold, Hold.status == "HELD")[0]
        self.age(other.id)
        late = self.order("DELAYED")
        with transaction() as db:
            h = db.get(Order, late).hold
        self.age(h)
        self.call(tick)
        self.call(tick)
        with transaction() as db:
            self.assertEqual(db.get(Order, late).payment, "SUCCESS")
            self.assertEqual(db.get(Hold,h).status, "COMMITTED")
            self.assertEqual(db.get(Slot, self.live.slot).used, 1)

    def test_budget_release_and_suspension(self):
        from backend.launches import evaluate, suspend
        with transaction() as db:
            launch = db.get(Launch, self.pilot.id)
            launch.status = "OPEN"
            launch.budget = 6500
        h = self.hold(self.a,self.pilot)
        with transaction() as db:
            l = db.get(Launch,self.pilot.id)
            self.assertIn("LEARNING_BUDGET_EXCEEDED",evaluate(db,l)["reasons"])
            self.assertEqual(evaluate(db,l)["held"],6500)
        self.call(pay, self.a, Payment(id=h,outcome="FAILURE"), uid())
        with transaction() as db:
            self.assertEqual(db.get(Launch,self.pilot.id).spent,0)
        h=self.hold()
        self.call(suspend,self.source,self.live.id)
        with self.assertRaisesRegex(HTTPException,"PERMISSION_SUSPENDED"):
            self.call(pay,self.a,Payment(id=h,outcome="SUCCESS"),uid())
