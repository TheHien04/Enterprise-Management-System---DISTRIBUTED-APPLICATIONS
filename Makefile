.PHONY: help up down build logs ps clean test-unit test-integration lock-python test-load

help:
	@echo "UDPT - Enterprise Business Management System"
	@echo ""
	@echo "  make up       Start all services (Docker Compose)"
	@echo "  make down     Stop all services"
	@echo "  make build    Build all Docker images"
	@echo "  make logs     Tail logs"
	@echo "  make ps       Show running containers"
	@echo "  make clean    Remove containers and volumes"
	@echo "  make test-unit Run backend unit tests"
	@echo "  make test-integration Run live-stack integration scenarios"
	@echo "  make lock-python Refresh the Python 3.11 dependency constraints"
	@echo "  make test-load Run a bounded local read-only k6 smoke check"

up:
	docker compose up -d --build

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f

ps:
	docker compose ps

clean:
	docker compose down -v

test-unit:
	pip install -c backend/constraints-py311.txt -e ".[test]" -r backend/libs/udpt_common/requirements.txt
	pip install --no-deps -e backend/libs/udpt_common
	pytest backend/tests/unit -q

test-integration:
	pip install -c backend/constraints-py311.txt -e ".[test]" -r backend/libs/udpt_common/requirements.txt
	pip install --no-deps -e backend/libs/udpt_common
	UDPT_REQUIRE_INTEGRATION=true pytest backend/tests/integration -q

lock-python:
	sh scripts/compile_python_constraints.sh

test-load:
	k6 run scripts/load/logistics-smoke.js
