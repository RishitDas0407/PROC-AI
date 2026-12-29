"""Exercise the built ZIP using a fresh venv and disposable production-mode database."""

import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

from browser_test import workflow


def verify(work):
    release = work / "release"
    with ZipFile("BIAL-release.zip") as archive:
        archive.extractall(release)
    subprocess.run([sys.executable, "-m", "venv", str(work / "venv")], check=True)
    python = str(work / "venv/bin/python")
    data = work / "private"
    env = {
        **os.environ,
        "BIAL_MODE": "production",
        "BIAL_SECRET_KEY": secrets.token_urlsafe(48),
        "BIAL_DATA": str(data),
    }
    env.pop("PYTHONPATH", None)

    def run(*args, check=True):
        return subprocess.run(
            [python, *args],
            cwd=release,
            env=env,
            check=check,
            stdout=subprocess.PIPE,
            text=True,
        )

    run("-m", "pip", "install", "-q", "-r", "requirements.lock")
    run("-m", "pip", "check")
    accounts = dict(line.split() for line in run("setup_pilot.py").stdout.splitlines())
    assert len(accounts) == 8 and len(set(accounts.values())) == 8
    files = {f.name: f.read_bytes() for f in data.iterdir()}
    assert set(files) == {"workspace.db", "hashes.json"}
    assert all(p.encode() not in files["hashes.json"] for p in accounts.values())
    retry = run("setup_pilot.py", check=False)
    assert retry.returncode and not retry.stdout
    assert files == {f.name: f.read_bytes() for f in data.iterdir()}
    with sqlite3.connect(data / "workspace.db") as db:
        rows = db.execute("SELECT data FROM tenders").fetchall()
        assert len(rows) == 1
        tender = json.loads(rows[0][0])
        assert tender["test"] and tender["published"] and not tender["reviews"]
        assert {u: len(bids) for u, bids in tender["bids"].items()} == {
            "Sparkline": 2,
            "Clearview": 1,
            "Nimbus": 1,
        }
        assert db.execute("SELECT count(*) FROM files").fetchone()[0] == 12
    run("-c", "import production")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        address = sock.getsockname()
    env["BIAL_PORT"] = str(address[1])
    with subprocess.Popen([python, "production.py"], cwd=release, env=env) as proc:
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError("Waitress exited")
                with socket.socket() as probe:
                    if probe.connect_ex(address) == 0:
                        break
                time.sleep(0.1)
            else:
                raise TimeoutError("Waitress did not start")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
                workflow(
                    browser,
                    f"http://127.0.0.1:{address[1]}",
                    SimpleNamespace(credentials=accounts),
                    1366,
                    pilot=True,
                )
                browser.close()
        finally:
            proc.terminate()
    print("Pilot release verified")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(temp))
