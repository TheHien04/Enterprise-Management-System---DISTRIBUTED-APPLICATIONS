.PHONY: help up down build logs ps clean test-unit test-integration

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
	pip install -e ".[test]" -e backend/libs/udpt_common
	pytest backend/tests/unit -q

test-integration:
	pip install -e ".[test]"
	UDPT_REQUIRE_INTEGRATION=true pytest backend/tests/integration -q
