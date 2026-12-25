"""Windows local demo entry point."""

import threading, webbrowser
from app import app, db, seed
from sqlalchemy import inspect
from werkzeug.serving import make_server

if __name__ == "__main__":
    with app.app_context():
        if not inspect(db.engine).has_table("bit_term"):
            if db.engine.dialect.name == "mysql":
                raise SystemExit(
                    "Run flask import-demo or flask seed first. See README.md."
                )
            seed()
    server = make_server("127.0.0.1", 5055, app, threaded=True)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Open {url} in your browser. Press Ctrl+C here to stop.", flush=True)
    threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    server.serve_forever()
