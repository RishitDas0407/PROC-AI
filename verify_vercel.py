"""Exercise the Vercel entry point on a disposable local PostgreSQL database."""

import os
import secrets
import shutil
import subprocess
import sys
from threading import Thread
from types import SimpleNamespace

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from browser_test import workflow


def main():
    host = os.environ["PGHOST"]
    if not host.startswith("/"):
        raise SystemExit("Set PGHOST to a local PostgreSQL Unix socket directory")
    name = "bial_test_" + secrets.token_hex(8)
    os.environ.update(
        DATABASE_URL=f"host={host} dbname={name}",
        BIAL_SECRET_KEY=secrets.token_urlsafe(48),
        VERCEL="1",
    )
    subprocess.run(["createdb", name], check=True)
    try:
        cmd = [sys.executable, "setup_vercel.py"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        credentials = dict(line.split() for line in result.stdout.splitlines())
        retry = subprocess.run(cmd, capture_output=True, text=True, check=False)
        assert (
            retry.returncode and "DuplicateTable" in retry.stderr and not retry.stdout
        )
        from api.index import app
        from app import pdf

        with (
            make_server("127.0.0.1", 0, app, threaded=True) as server,
            sync_playwright() as pw,
        ):
            Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            try:
                workflow(
                    browser,
                    f"http://127.0.0.1:{server.server_port}",
                    SimpleNamespace(credentials=credentials, pdf=pdf),
                    1366,
                    pilot=True,
                )
            finally:
                browser.close()
                server.shutdown()
        subprocess.run(
            [
                sys.executable,
                "-c",
                """
from api.index import app
from app import connect_postgres
import json
with connect_postgres() as db:
    data=json.loads(db.execute("SELECT data FROM tenders WHERE id='T-DEMO-001'").fetchone()[0])
    assert data["decision"].startswith("Clearview")
    assert db.execute("SELECT count(*) FROM files WHERE tender='T-DEMO-001'").fetchone()[0]==12
""",
            ],
            check=True,
        )
        print("PostgreSQL persistence verified")
    finally:
        subprocess.run(["dropdb", name], check=True)


if __name__ == "__main__":
    main()
