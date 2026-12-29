.PHONY: start test build typecheck docker clean

start:
	./start.sh

test:
	cd server && ../.venv/bin/pytest -v

typecheck:
	cd web && npm run typecheck

build: typecheck
	cd web && npm run build

docker:
	docker compose up --build

clean:
	rm -f server/data/qel_lab.db server/data/qel_lab.db-shm server/data/qel_lab.db-wal
	rm -rf web/dist .pytest_cache server/.pytest_cache
