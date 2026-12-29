"""Launch the local demo on an available loopback port."""

import webbrowser
from threading import Thread

from werkzeug.serving import make_server

from app import app, credentials, production, users

if __name__ == "__main__":
    if production:
        raise RuntimeError("Use production.py")
    with make_server("127.0.0.1", 0, app, threaded=True) as server:
        url = f"http://127.0.0.1:{server.server_port}/login"
        print("\nBIAL demo accounts")
        for user in users:
            print(f"{user:14} {credentials[user]}")
        print(f"\nOpen {url}\nKeep this window open. Press Ctrl+C to stop.", flush=True)
        Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        server.serve_forever()
