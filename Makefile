# CompeteAI Makefile
# Usage: make [target]

.PHONY: help install dev test lint format docker-build docker-run clean

# Default target
help:
	@echo "CompeteAI Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install        Install dependencies (including dev)"
	@echo "  make dev           Start development server"
	@echo ""
	@echo "Testing:"
	@echo "  make test          Run all tests"
	@echo "  make test-cov      Run tests with coverage report"
	@echo "  make test-unit     Unit tests only"
	@echo "  make test-integ    Integration tests only"
	@echo ""
	@echo "Linting & Formatting:"
	@echo "  make lint          Run all linters"
	@echo "  make format        Auto-format code (black + isort)"
	@echo "  make format-check  Check formatting without changes"
	@echo ""
	@echo "Database:"
	@echo "  make db-init       Initialize database"
	@echo "  make db-migrate    Run migrations"
	@echo "  make db-reset      Reset database (WARNING: drops data)"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-build  Build all Docker images"
	@echo "  make docker-run    Start all services"
	@echo "  make docker-stop   Stop all services"
	@echo "  make docker-clean  Remove containers and volumes"
	@echo ""
	@echo "Celery:"
	@echo "  make celery        Start Celery worker"
	@echo "  make celery-beat   Start Celery beat scheduler"
	@echo "  make flower        Start Flower monitoring"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean         Remove temporary files"
	@echo "  make logs          Show application logs"

# === SETUP ===
install:
	pip install -r requirements.txt
	pip install black flake8 mypy isort pytest pytest-cov pytest-mock

# === DEVELOPMENT ===
dev:
	FLASK_ENV=development FLASK_DEBUG=1 flask run --host=0.0.0.0 --port=5000

# === TESTING ===
test:
	pytest tests/ -v

test-cov:
	pytest tests/ -v --cov=backend --cov-report=html
	@echo "Coverage report generated at htmlcov/index.html"

test-unit:
	pytest tests/unit/ -v

test-integ:
	pytest tests/integration/ -v

# === LINTING & FORMATTING ===
lint:
	@echo "Running flake8..."
	flake8 backend/
	@echo "Running mypy..."
	mypy backend/ --ignore-missing-imports
	@echo "All checks passed!"

format:
	black backend/ tests/
	isort backend/ tests/

format-check:
	black --check backend/ tests/
	isort --check-only backend/ tests/

# === DATABASE ===
db-init:
	flask --app backend.app db init
	flask --app backend.app db migrate -m "Initial migration"
	flask --app backend.app db upgrade

db-migrate:
	flask --app backend.app db migrate -m "$(msg)" || true

db-upgrade:
	flask --app backend.app db upgrade

db-reset:
	@echo "WARNING: This will drop all data!"
	flask --app backend.app db downgrade base
	flask --app backend.app db upgrade

# === DOCKER ===
docker-build:
	docker-compose -f docker-compose.yml build

docker-run:
	docker-compose -f docker-compose.yml up -d

docker-stop:
	docker-compose -f docker-compose.yml down

docker-clean:
	docker-compose -f docker-compose.yml down -v
	docker system prune -f

docker-logs:
	docker-compose -f docker-compose.yml logs -f

# === CELERY ===
celery:
	celery -A backend.tasks.celery_app worker --loglevel=INFO --concurrency=4

celery-beat:
	celery -A backend.tasks.celery_app beat --loglevel=INFO

flower:
	celery -A backend.tasks.celery_app flower --port=5555

# === CLEANUP ===
clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	rm -rf .coverage htmlcov/ .pytest_cache/ .mypy_cache/ .ruff_cache/
	rm -rf build/ dist/ *.egg-info/

logs:
	tail -f logs/competeai.log

# === PRODUCTION ===
production-build:
	docker-compose -f docker-compose.yml build --no-cache
	docker-compose -f docker-compose.yml push

deploy-prod:
	./deploy.sh production
