from fastapi import HTTPException
from backend.access import scoped_launch, recipe_doc
from backend.db import identity
from .base import *


class Access(Case):
    def test_guessed_merchant_ids(self):
        with transaction() as db:
            for role in ["host", "source"]:
                other = save(db, User(role=role, name="Other merchant"))
                with self.assertRaises(HTTPException) as denied:
                    scoped_launch(db, other, self.live.id)
                self.assertEqual(denied.exception.status_code, 404)
                with self.assertRaises(HTTPException):
                    recipe_doc(db, other, self.live.recipe)
            self.assertTrue(recipe_doc(db, self.host, self.live.recipe).document)

    def test_cross_role(self):
        with transaction() as db:
            for actor in (self.a, self.ops):
                with self.assertRaises(HTTPException):
                    recipe_doc(db, actor, self.live.recipe)
            with self.assertRaises(HTTPException):
                identity(db, self.host.id, "source ops")
            with self.assertRaises(HTTPException):
                scoped_launch(db, self.a, self.pilot.id)
