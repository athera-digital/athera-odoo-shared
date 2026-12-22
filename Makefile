# Standard contract — CI and Claude only ever call these targets.
.PHONY: setup dev lint test build up down logs

IMAGE ?= ghcr.io/athera-digital/athera-odoo
TAG ?= dev
MODULES := athera_base,athera_dbfilter,athera_insight,athera_gl_tb
RUFF := docker run --rm -v "$(CURDIR)":/src -w /src ghcr.io/astral-sh/ruff:0.17.6
COMPOSE := IMAGE=$(IMAGE) TAG=$(TAG) docker compose --profile local

setup:   ## nothing to install on the host: everything runs in containers
	@echo "n/a"

dev: build   ## local Odoo on http://127.0.0.1:8069 (db "dev")
	$(COMPOSE) run --rm --service-ports odoo -d dev -i $(MODULES) --dev=reload,xml

lint:    ## ruff lint + format check
	$(RUFF) check .
	$(RUFF) format --check .

test: build   ## install the shared addons in throwaway DBs and run their tests
	$(COMPOSE) run --rm odoo -d test -i athera_base,athera_dbfilter,athera_insight,athera_account --test-enable --test-tags /athera_base,/athera_dbfilter,/athera_insight,/athera_account \
		--load base,rpc,web,athera_dbfilter --log-level=test && \
	$(COMPOSE) run --rm odoo -d test_gl_tb -i l10n_id,athera_insight,athera_gl_tb,athera_analytics,athera_l10n_id_reports,athera_bank_statement_import,athera_bank_reconcile,athera_l10n_id_pph_final,athera_fnb,athera_retail,athera_3pl,athera_laundry,athera_accounting,athera_finance,athera_finance_reports,athera_accounting_reports,athera_account_followup,athera_asset,athera_account_deferred,athera_budget,athera_approvals,athera_approvals_purchase,athera_approvals_account,athera_approvals_hr,athera_helpdesk,athera_stock_barcode,athera_sale_recurring,athera_rental,athera_payroll,athera_l10n_id_payroll,athera_payroll_holidays,athera_payroll_attendance,athera_hotel,athera_hotel_pos,athera_rental_fleet,athera_rental_recurring,athera_plantation,athera_plantation_payroll,athera_consolidation,athera_l10n_id_pkp,athera_chatter_bottom --test-enable --test-tags /athera_insight:TestRoles,/athera_gl_tb,/athera_analytics,/athera_l10n_id_reports,/athera_bank_statement_import,/athera_bank_reconcile,/athera_l10n_id_pph_final,/athera_fnb,/athera_retail,/athera_3pl,/athera_laundry,/athera_accounting,/athera_finance,/athera_finance_accounting,/athera_finance_reports,/athera_accounting_reports,/athera_account_followup,/athera_asset,/athera_account_deferred,/athera_budget,/athera_approvals,/athera_approvals_purchase,/athera_approvals_account,/athera_approvals_hr,/athera_helpdesk,/athera_stock_barcode,/athera_sale_recurring,/athera_rental,/athera_payroll,/athera_l10n_id_payroll,/athera_payroll_holidays,/athera_payroll_attendance,/athera_hotel,/athera_hotel_pos,/athera_rental_fleet,/athera_rental_recurring,/athera_plantation,/athera_plantation_payroll,/athera_consolidation,/athera_l10n_id_pkp,/athera_chatter_bottom \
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
