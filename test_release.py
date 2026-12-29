"""Standalone checks that also run against an extracted production artifact."""

import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class Production(unittest.TestCase):
    def test_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {
                **os.environ,
                "BIAL_MODE": "production",
                "BIAL_DATA": folder,
                "BIAL_SECRET_KEY": secrets.token_urlsafe(40),
            }

            def run(*args, ok=True):
                result = subprocess.run(
                    [sys.executable, *args],
                    env=env,
                    capture_output=True,
                    check=False,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(result.returncode == 0, ok, result.stderr)
                return result.stdout

            run("-c", "import production", ok=False)
            accounts = run("accounts.py")
            run("accounts.py", ok=False)
            key = env.pop("BIAL_SECRET_KEY")
            run("-c", "import production", ok=False)
            env["BIAL_SECRET_KEY"] = key
            env["FIXTURE_PASSWORD"] = accounts.splitlines()[0].split()[1]
            self.assertNotIn(
                env["FIXTURE_PASSWORD"], (Path(folder) / "hashes.json").read_text()
            )
            run("-c", "import production")
            with sqlite3.connect(Path(folder) / "workspace.db") as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
                db.execute("PRAGMA user_version=0")
                db.execute(
                    "INSERT INTO files VALUES ('fixture','fiction','Orchid','sample',?)",
                    (b"sample",),
                )
            run("-c", "import production")
            run(
                "-c",
                """
import os
from production import app
from app import db
assert db.execute("PRAGMA user_version").fetchone()[0]==1
assert db.execute("SELECT body FROM files WHERE id='fixture'").fetchone()[0]==b'sample'
c=app.test_client()
url="https://fictional.test"
resp=c.get('/login',base_url=url)
assert resp.status_code==200
assert all(k in resp.headers["Set-Cookie"] for k in ["__Host-bial","Secure","HttpOnly","SameSite=Strict"])
with c.session_transaction(base_url=url) as s: token=s["csrf"]
assert c.post("/login",base_url=url,data=dict(user="Owner",password="wrong",csrf=token)).status_code==403
assert c.post("/login",base_url=url,data=dict(user="Owner",password=os.environ['FIXTURE_PASSWORD'],csrf=token)).status_code==302
home=c.get("/",base_url=url)
assert "Create tender" in home.text and "Load demo tender" not in home.text
with c.session_transaction(base_url=url) as s: token=s["csrf"]
assert c.post("/demo",base_url=url,data=dict(csrf=token)).status_code==403
assert c.post("/new",base_url=url).status_code==403
assert c.get("/static/hashes.json",base_url=url).status_code==404
""",
            )
            self.assertFalse((Path(folder) / "accounts.json").exists())
