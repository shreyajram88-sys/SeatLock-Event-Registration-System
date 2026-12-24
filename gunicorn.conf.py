"""Production server. Each thread holds at most one database connection, so
workers x threads must stay below PostgreSQL's max_connections (100 by default).
Extra requests wait in the queue instead of failing."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
worker_class = "gthread"
workers = int(os.environ.get("WEB_WORKERS", "2"))
threads = int(os.environ.get("WEB_THREADS", "8"))
timeout = 30
backlog = 2048
# The app logs one JSON line per request itself.
accesslog = None
