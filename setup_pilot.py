"""Offline, one-time initialization of a dedicated private pilot directory."""

import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

from accounts import provision


def main():
    if (
        os.getenv("BIAL_MODE") != "production"
        or len(os.getenv("BIAL_SECRET_KEY", "")) < 32
    ):
        raise SystemExit(
            "Require production mode and a dedicated BIAL_SECRET_KEY (32+ characters)."
        )
    target = Path(os.getenv("BIAL_DATA", ""))
    if not target.is_absolute() or target.resolve().is_relative_to(
        Path(__file__).resolve().parent
    ):
        raise SystemExit(
            "Use an absolute BIAL_DATA path outside the release directory."
        )
    if target.is_symlink() or target.exists():
        raise SystemExit(
            "Refusing to initialize an existing path. Choose a new pilot directory."
        )
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".pilot-") as folder:
        stage = Path(folder)
        passwords = provision(stage)
        os.environ["BIAL_DATA"] = folder
        # Import only after configuring the staged, production-mode database.
        from app import app, fictional_tender, g, log, root

        if root != stage or not app.config["SESSION_COOKIE_SECURE"]:
            raise RuntimeError("Unexpected workspace or cookie policy")
        with app.app_context(), sqlite3.connect(stage / "workspace.db") as db:
            g.db = db
            g.user = "Pilot setup"
            db.execute("BEGIN IMMEDIATE")
            tender = fictional_tender()
            log(tender, "Private pilot initialized with fictional data")
            db.execute(
                "INSERT INTO tenders VALUES (?,?)", (tender["id"], json.dumps(tender))
            )
        # Publish the complete directory only after the database commits.
        stage.rename(target)
    print(
        "Private pilot initialized. Store these one-time credentials securely.",
        file=sys.stderr,
    )
    for user, password in passwords.items():
        print(user, password)


if __name__ == "__main__":
    main()
