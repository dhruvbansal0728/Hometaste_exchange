import os
import subprocess
import threading
import socket
import time
from pathlib import Path
from unittest.mock import patch

import uvicorn
from fastapi.staticfiles import StaticFiles
from backend import db as database
from backend.main import app
from backend.seed import seed


def run():
    subprocess.run(["node","node_modules/typescript/bin/tsc","--noEmit"],check=True)
    subprocess.run(["node","node_modules/vite/bin/vite.js","build"],check=True)
    database.engine = database.engine_for(".local/browser.db")
    database.migrate(database.engine)
    from backend.models import Base
    with database.engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    with database.transaction() as db:
        seed(db)
    app.mount("/", StaticFiles(directory="dist",html=True))
    with socket.socket() as sock, patch("backend.provider.config",return_value=("","","")):
        sock.bind(("127.0.0.1",0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app,log_level="warning",access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            while not server.started:
                if not thread.is_alive():
                    raise RuntimeError("Test server failed")
                time.sleep(.05)
            tmp = str(Path(".local").absolute())
            env = dict(os.environ, TEST_URL=f"http://127.0.0.1:{port}",TEMP=tmp,TMP=tmp,TMPDIR=tmp)
            subprocess.run(["node","tests/browser.mjs"],env=env,check=True)
        finally:
            server.should_exit=True
            thread.join(5)
