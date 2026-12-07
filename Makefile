# Standard contract — CI and Claude only ever call these targets.
# Replace the commands per stack (see ~/.claude/templates/stacks.md).
# A target that doesn't apply must print n/a and exit 0.

.PHONY: setup dev lint test build up down logs

COMPOSE ?= docker compose

setup:   ## install deps, copy .env
	@test -f .env || cp .env.example .env
	@echo "n/a (stack lands in Phase 4-6)"

dev:     ## run app locally with hot reload
	@echo "n/a"

lint:    ## lint + format check
	@echo "n/a"

test:    ## unit/integration tests
	@echo "n/a"

build:   ## build docker images
	@echo "n/a (stack lands in Phase 4-6)"

up down logs:
	@echo "n/a (stack lands in Phase 4-6)"
