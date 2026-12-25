#!/bin/sh
# Start of the demo container: the database is private, so it is migrated and seeded from here.
set -eu
alembic upgrade head
python -m copilot.demo.seed
exec copilot mcp --http --host 0.0.0.0 --port 8000
