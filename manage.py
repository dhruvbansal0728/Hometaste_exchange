import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / ".packages"))
Path(".local").mkdir(exist_ok=True)

from backend.db import engine, transaction, migrate
from backend.seed import seed
from backend.models import Base


def prepare(action):
    migrate(engine)
    if action == "reset":
        with engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())
        print("Reset local simulation rows")
    else:
        with transaction() as db:
            seed(db)
        print("Schema and demo accounts ready")


def dev():
    import subprocess
    import threading
    import uvicorn
    from backend.main import app
    prepare("seed")
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8000, access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    import time
    while thread.is_alive() and not server.started:
        time.sleep(.05)
    if not server.started:
        raise SystemExit("Local API could not start")
    try:
        subprocess.run(["node","node_modules/vite/bin/vite.js"], check=True)
    except KeyboardInterrupt:
        pass
    finally:
        server.should_exit = True
        thread.join(5)


if __name__ == "__main__":
    action = sys.argv[1]
    if action in ("reset", "seed"):
        prepare(action)
    elif action == "dev":
        dev()
    elif action == "test":
        import unittest
        suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            sys.exit(1)
        from tests.browser_runner import run
        run()
    elif action == "browser":
        from tests.browser_runner import run
        run()
    else:
        raise SystemExit("Use reset, seed or test")
