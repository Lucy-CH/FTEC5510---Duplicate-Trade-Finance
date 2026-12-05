# FTEC5510 · Duplicate Financing Screener — unified command entry point
# Usage: make help

SHELL          := /bin/bash
.DEFAULT_GOAL  := help

BACKEND_DIR    := backend
FRONTEND_DIR   := frontend
VENV           := $(BACKEND_DIR)/.venv
PY             := $(VENV)/bin/python
PIP            := $(VENV)/bin/pip
UVICORN        := $(VENV)/bin/uvicorn
ALEMBIC        := $(VENV)/bin/alembic
PYTEST         := $(VENV)/bin/python -m pytest

COMPOSE        := docker compose
DB_CONTAINER   := ftec5510-postgres
DB_WAIT_SECS   ?= 60
BACKEND_PORT   ?= 8000

.PHONY: help venv install \
        db-up db-down db-reset db-logs db-wait \
        migrate-up migrate-down migrate-base migrate-new migrate-current migrate-history migrate-stamp migrate-check \
        seed seed-reset \
        backend frontend dev test

## ---------------------------------------------------------------------------
## Help
## ---------------------------------------------------------------------------

help: ## 显示所有命令 / Show this help
	@echo ""
	@echo "FTEC5510 Duplicate Financing Screener — make targets"
	@echo ""
	@awk 'BEGIN {FS = ":.*## "} \
	     /^## -+$$/ {next} \
	     /^## / {printf "\n\033[1m%s\033[0m\n", substr($$0, 4); next} \
	     /^[a-zA-Z0-9_-]+:.*## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "  Variables: MSG=\"...\" (migrate-new), DB_WAIT_SECS=$(DB_WAIT_SECS), BACKEND_PORT=$(BACKEND_PORT)"
	@echo ""

## ---------------------------------------------------------------------------
## Environment / 环境
## ---------------------------------------------------------------------------

venv: ## 创建 backend/.venv（Python 3.10+）/ Create the backend virtualenv
	@test -x $(PY) || python3 -m venv $(VENV)
	@$(PIP) install --upgrade pip -q

install: venv ## 安装后端与前端依赖 / Install backend + frontend dependencies
	$(PIP) install -r $(BACKEND_DIR)/requirements.txt
	cd $(FRONTEND_DIR) && npm install

## ---------------------------------------------------------------------------
## Docker PostgreSQL / 数据库容器
## ---------------------------------------------------------------------------

db-up: ## 启动 PostgreSQL 并等待 healthy / Start PostgreSQL and wait until healthy
	$(COMPOSE) up -d
	@$(MAKE) --no-print-directory db-wait

db-wait: ## 等待容器 healthy（内部使用）/ Wait for the container healthcheck
	@printf "Waiting for $(DB_CONTAINER) to become healthy"; \
	for i in $$(seq 1 $(DB_WAIT_SECS)); do \
	  status=$$(docker inspect --format '{{.State.Health.Status}}' $(DB_CONTAINER) 2>/dev/null || echo starting); \
	  if [ "$$status" = "healthy" ]; then echo " ✓"; exit 0; fi; \
	  printf "."; sleep 1; \
	done; \
	echo ""; echo "ERROR: $(DB_CONTAINER) not healthy after $(DB_WAIT_SECS)s"; $(COMPOSE) ps; exit 1

db-down: ## 停止容器（保留数据卷）/ Stop containers, keep the pgdata volume
	$(COMPOSE) down

db-reset: ## 删除数据卷并重建空库 / Destroy the volume and recreate an empty database
	$(COMPOSE) down -v
	$(COMPOSE) up -d
	@$(MAKE) --no-print-directory db-wait

db-logs: ## 查看 PostgreSQL 日志 / Tail PostgreSQL logs
	$(COMPOSE) logs -f db

## ---------------------------------------------------------------------------
## Alembic migrations / 表结构版本管理
## ---------------------------------------------------------------------------

migrate-up: ## 升级到最新版本并刷新 llm_readonly 权限 / Upgrade to head and refresh read-only grants
	cd $(BACKEND_DIR) && ../$(ALEMBIC) upgrade head
	cd $(BACKEND_DIR) && ../$(PY) -c "from db import grant_readonly_role; grant_readonly_role(); print('llm_readonly grants refreshed')"

migrate-down: ## 回退 1 个版本 / Downgrade one revision
	cd $(BACKEND_DIR) && ../$(ALEMBIC) downgrade -1

migrate-base: ## 回退到空库 / Downgrade to an empty schema
	cd $(BACKEND_DIR) && ../$(ALEMBIC) downgrade base

migrate-new: ## 按 models.py 变更自动生成迁移，需 MSG="描述" / Autogenerate a revision (requires MSG)
	@if [ -z "$(MSG)" ]; then \
	  echo "ERROR: MSG is required, e.g.  make migrate-new MSG=\"add currency index\""; exit 1; \
	fi
	cd $(BACKEND_DIR) && ../$(ALEMBIC) revision --autogenerate -m "$(MSG)"

migrate-current: ## 查看数据库当前版本 / Show the current database revision
	cd $(BACKEND_DIR) && ../$(ALEMBIC) current --verbose

migrate-history: ## 查看迁移历史 / Show migration history
	cd $(BACKEND_DIR) && ../$(ALEMBIC) history --verbose

migrate-stamp: ## 给已用 create_all 建表的库打基线标记 / Stamp an existing database as head
	cd $(BACKEND_DIR) && ../$(ALEMBIC) stamp head

migrate-check: ## 校验 models 与迁移是否一致 / Fail if models drift from migrations
	cd $(BACKEND_DIR) && ../$(ALEMBIC) check

## ---------------------------------------------------------------------------
## Seed data / 演示数据
## ---------------------------------------------------------------------------

seed: ## 幂等灌入初始数据（库为空时）/ Idempotent seed when the database is empty
	cd $(BACKEND_DIR) && ../$(PY) -c "from db import SessionLocal, init_db; from seed import seed_if_empty; init_db(); s = SessionLocal(); seed_if_empty(s); s.close(); print('seed ok')"

seed-reset: ## 清空并重置为 12 条 Bank A + 14 条申请 / Reset to the seed snapshot
	cd $(BACKEND_DIR) && ../$(PY) -c "from db import SessionLocal, init_db; from seed import reset_database; init_db(); s = SessionLocal(); reset_database(s); s.close(); print('seed reset ok')"

## ---------------------------------------------------------------------------
## Run & test / 启动与测试
## ---------------------------------------------------------------------------

backend: ## 启动 FastAPI（--reload, :8000）/ Start FastAPI with reload
	cd $(BACKEND_DIR) && ../$(UVICORN) main:app --reload --port $(BACKEND_PORT)

frontend: ## 启动 Vite 前端（:5173）/ Start the Vite dev server
	cd $(FRONTEND_DIR) && npm run dev

dev: db-up ## 启库后并行启动前后端，Ctrl+C 一并退出 / Start DB, backend and frontend together
	@trap 'echo ""; echo "Stopping dev servers..."; kill 0' INT TERM EXIT; \
	( cd $(BACKEND_DIR) && ../$(UVICORN) main:app --reload --port $(BACKEND_PORT) ) & \
	( cd $(FRONTEND_DIR) && npm run dev ) & \
	wait

test: ## 运行后端 pytest / Run the backend test-suite
	cd $(BACKEND_DIR) && ../$(PYTEST) -q
