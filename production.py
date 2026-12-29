"""Production WSGI entry point. Bind behind an HTTPS reverse proxy."""

import os

if os.environ.get("BIAL_MODE") != "production":
    raise RuntimeError("Set BIAL_MODE=production before starting the service")

from app import app

if __name__ == "__main__":
    from waitress import serve

    serve(
        app,
        host="127.0.0.1",
        port=int(os.getenv("BIAL_PORT", "8080")),
        max_request_body_size=25 * 1024 * 1024,
    )
