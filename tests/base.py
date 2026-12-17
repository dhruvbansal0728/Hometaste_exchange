import unittest
from backend import db as database
from backend.models import *
from backend.db import transaction, all_rows, save
from backend.seed import seed


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = database.engine
        database.engine = database.engine_for(".local/tests.db")
        database.migrate(database.engine)

    @classmethod
    def tearDownClass(cls):
        database.engine.dispose()
        database.engine = cls.previous

    def setUp(self):
        with database.engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())
        with transaction() as db:
            seed(db)
            self.a, self.b, self.c, self.source, self.host, self.ops = all_rows(db, User)
            self.live, self.pilot, self.expired, self.loss, *self.research = all_rows(db, Launch)
