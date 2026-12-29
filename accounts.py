"""Provision the fixed workspace roles once, on a private volume."""

import json
import os
import secrets
from pathlib import Path

from werkzeug.security import generate_password_hash

vendors = ["Sparkline", "Clearview", "Nimbus", "Orchid"]
panel = ["Asha", "Dev"]
admins = ["Owner", "Admin"]
users = admins + panel + vendors


def provision(root: Path) -> dict[str, str]:
    passwords = {u: secrets.token_urlsafe(24) for u in users}
    hashes = {u: generate_password_hash(p) for u, p in passwords.items()}
    with (root / "hashes.json").open("x") as stream:
        json.dump(hashes, stream)
    return passwords


if __name__ == "__main__":
    root = Path(os.environ["BIAL_DATA"])
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not root.is_absolute() or (root / "accounts.json").exists():
        raise SystemExit("Use an absolute, separate production data directory.")
    passwords = provision(root)
    for u, p in passwords.items():
        print(u, p)
