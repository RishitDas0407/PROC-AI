"""Run once from a trusted terminal against an empty, dedicated pilot database."""

import getpass
import json
import os
import secrets
import sys

from werkzeug.security import generate_password_hash

from accounts import users


def main():
    if sys.stdin.isatty():
        for name in ("DATABASE_URL", "BIAL_SECRET_KEY"):
            if not os.getenv(name):
                os.environ[name] = getpass.getpass(f"{name} (hidden): ")
    os.environ.update(BIAL_MODE="production", BIAL_STORAGE="postgres")
    from app import app, connect_postgres, fictional_tender, g, log, postgres

    if not postgres:
        raise RuntimeError("PostgreSQL required")
    passwords = {name: secrets.token_urlsafe(24) for name in users}
    with app.app_context(), connect_postgres() as db:
        g.db = db
        g.user = "Pilot setup"
        # Transactional DDL deliberately fails on repeat, including concurrent attempts.
        db.execute(
            "CREATE TABLE pilot_accounts (name text PRIMARY KEY, hash text NOT NULL)"
        )
        db.execute(
            "CREATE TABLE tenders (id text PRIMARY KEY, data text NOT NULL, updated timestamptz NOT NULL DEFAULT now())"
        )
        db.execute(
            "CREATE TABLE files (id text PRIMARY KEY, tender text, vendor text, name text, body bytea NOT NULL)"
        )
        for name, password in passwords.items():
            db.execute(
                "INSERT INTO pilot_accounts VALUES (%s,%s)",
                (name, generate_password_hash(password)),
            )
        tender = fictional_tender()
        log(tender, "Private pilot initialized with fictional data")
        db.execute(
            "INSERT INTO tenders(id,data) VALUES (%s,%s)",
            (tender["id"], json.dumps(tender)),
        )
    for name, password in passwords.items():
        print(name, password)


if __name__ == "__main__":
    main()
