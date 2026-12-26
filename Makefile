.PHONY: up

# Everything needed before using the copilot: Docker, the database and pending migrations.
up:
	@docker info >/dev/null 2>&1 || { \
		if [ "$$(uname)" != Darwin ]; then echo "Start Docker and run make up again."; exit 1; fi; \
		echo "Starting Docker..."; open -a Docker || exit 1; \
		for _ in $$(seq 60); do docker info >/dev/null 2>&1 && break; sleep 2; done; }
	docker compose up --detach --wait db
	uv run --env-file .env alembic upgrade head
