# Standard contract — CI and Claude only ever call these targets.
.PHONY: setup dev lint test build up down logs

IMAGE ?= ghcr.io/athera-digital/athera-odoo
TAG ?= dev
MODULES := athera_base,athera_dbfilter,athera_insight
RUFF := docker run --rm -v "$(CURDIR)":/src -w /src ghcr.io/astral-sh/ruff:0.17.6
COMPOSE := IMAGE=$(IMAGE) TAG=$(TAG) docker compose --profile local

setup:   ## nothing to install on the host: everything runs in containers
	@echo "n/a"

dev: build   ## local Odoo on http://127.0.0.1:8069 (db "dev")
	$(COMPOSE) run --rm --service-ports odoo -d dev -i $(MODULES) --dev=reload,xml

lint:    ## ruff lint + format check
	$(RUFF) check .
	$(RUFF) format --check .

test: build   ## install the shared addons in a throwaway DB and run their tests
	$(COMPOSE) run --rm odoo -d test -i $(MODULES) --test-enable --test-tags /athera_base,/athera_dbfilter,/athera_insight \
		--load base,rpc,web,athera_dbfilter --log-level=test; \
		rc=$$?; $(COMPOSE) down -v; exit $$rc

build:   ## build the athera-odoo image
	docker build -t $(IMAGE):$(TAG) .

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down -v

logs:
	$(COMPOSE) logs -f
