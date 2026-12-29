"""Vercel Python Function. Never run local demo mode here."""

import os

os.environ["BIAL_STORAGE"] = "postgres"
os.environ["BIAL_MODE"] = "production"

from app import app

__all__ = ["app"]
