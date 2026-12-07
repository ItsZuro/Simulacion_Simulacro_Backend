#!/bin/sh
set -eu
# Run one migration process on startup. Use a single replica for this prototype.
python -m alembic upgrade head
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
