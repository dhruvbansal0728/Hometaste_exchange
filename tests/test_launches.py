from fastapi import HTTPException
from backend.db import transaction
from backend.launches import *
from .test_checkout import Flow


class LaunchTests(Flow):
    def test_gates(self):
        with transaction() as db:
            self.assertFalse(evaluate(db, self.pilot)["reasons"])
            for launch, reason in [(self.expired, "PERMISSION_EXPIRED"),
                                   (self.loss, "NEGATIVE_HOST_CONTRIBUTION")]:
                self.assertIn(reason, evaluate(db, launch)["reasons"])
                with self.assertRaises(HTTPException):
                    transition(db, self.ops, LaunchAction(id=launch.id, action="OPEN"))
            l = db.get(Launch, self.pilot.id)
            l.permission, l.cost, l.approved, l.minimum = None, None, False, 2
            db.get(Recipe,l.recipe).status = "REJECTED"
            db.get(Slot,l.slot).capacity = 0
            reasons = evaluate(db, l)["reasons"]
            self.assertCountEqual(reasons, ["LEARNING_BUDGET_UNFUNDED", "PERMISSION_MISSING",
                "QUOTE_EXPIRED", "NO_QUALITY_APPROVAL", "DEMAND_BELOW_MINIMUM", "INSUFFICIENT_CAPACITY"])

    def test_source_and_host(self):
        self.hold()
        with self.assertRaises(HTTPException):
            self.call(capacity, self.host, Capacity(id=self.live.slot, capacity=0))
        self.call(permit, self.source, Permit(id=self.expired.id, scope="North Campus", days=20, royalty_bps=500))
        self.call(transition, self.ops, LaunchAction(id=self.expired.id, action="OPEN"))
        self.call(suspend, self.source, self.expired.id)
        with self.assertRaisesRegex(HTTPException, "PERMISSION_SUSPENDED"):
            self.call(transition, self.ops, LaunchAction(id=self.expired.id, action="OPEN"))

    def test_scenario(self):
        s = economics(Scenario())
        self.assertEqual([s[x] for x in ("platform","effective","breakeven","monthly","payback",
                                           "source","host")], [700,420,1191,-248000,None,600,3100])
        self.assertEqual(economics(Scenario(volume=2000))["payback"], 7.35)
        self.assertIsNone(economics(Scenario(delivery=5000))["breakeven"])
