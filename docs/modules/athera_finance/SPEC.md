# athera_finance — SPEC

Phase 5 step A2 (`docs/PHASE5.md`, track A). App **Keuangan** (Finance): money in and out of bank and cash accounts,
taken out of the CE *Invoicing* app and kept apart from the Accounting app (`athera_accounting`, A1).
Later Finance steps add aged receivable/payable (A3), follow-up (A4) and budget (A6) to this app.

## 1. Existing Odoo first (CE `account` 20, image `20.0-0.13.0`)
| CE / Athera already has | Used as |
|---|---|
| Payments `account.payment` (list, kanban, form, graph, search; states draft/paid/reconciled/canceled/rejected; filter *Outstanding* = not matched with bank), actions `action_account_payments(_payable)` and menus *Customers → Payments*, *Vendors → Payments* | CE actions reused by new menus in Keuangan; the two CE menus are **archived** while the app is installed (renaming them would lose CE's translations); pivot view added |
| `account.payment.paired_internal_transfer_payment_id`, `res.company.transfer_account_id` (liquidity transfer account), action `account.action_account_payments_transfer` whose `transfers_filter` no longer exists in CE 20; no screen creates a transfer | Wizard *Internal Transfer* (3a) creates the paired payments; filter `transfers_filter` added so the CE action works again |
| Journal dashboard `account.open_account_journal_dashboard_kanban` (balance per bank/cash journal) | Opened from the overview, filtered on bank/cash |
| Cash-flow analysis `account.action_account_cashflow_analysis` (statement lines graph/pivot) | Menu in Keuangan → Reporting |
| `athera_bank_statement_import` (MT940/CSV/XLSX) and `athera_bank_reconcile` (matching) | **Dependencies**; their menus move from *Accounting → Transactions* to Keuangan → Bank & Cash; Finance User is linked to their menus and to the auto-match action, gets ACL on their wizards, and passes the reconcile module's access check (`_athera_check_access` extended) |
| CE ACL: `account.group_account_basic` has CRUD on statements, statement lines, move lines, reconciliations | Finance User implies it (no full accounting features) |

New models: wizard *Internal Transfer* and the overview. Reason: CE has no model for them.

## 2. Users and access
| Group | Implies | Sees |
|---|---|---|
| *Finance App / User* `athera_finance.group_user` | `account.group_account_basic` | Keuangan: bank & cash, statement import + reconciliation, payments, transfers, cash reports; no journal entries or COA |
| *Finance App / Manager* `athera_finance.group_manager` | `group_user`, `account.group_account_manager` | + configuration (bank/cash journals, bank accounts, payment methods) |

Finance users get access to the import and reconcile wizards of the two bank modules (they required `account.group_account_user`).
CFO role (both managers) = glue module `athera_finance_accounting` (auto-installed when `athera_finance` and `athera_accounting` are both installed): group *CFO / Chief Accountant*.

## 3. Features
### 3a. Wizard *Internal Transfer* (`athera.finance.transfer.wizard`, User)
- Input: from journal, to journal (bank/cash, same company, different), amount (> 0), date, memo.
- Requires `company.transfer_account_id` (else error pointing to Settings).
- Creates and posts two payments without partner: outbound on *from* and inbound on *to*, both with destination account = transfer account,
  linked both ways by `paired_internal_transfer_payment_id`; their transfer-account lines are reconciled together.
- Opens the pair (list). Each payment form gets a smart button to its paired payment.
- Same currency only (the journals' currency); multi-currency transfers out of scope.

### 3b. Overview *Ikhtisar Keuangan* (app home, `athera.finance.overview`, one card per company)
Cash and bank balance (posted balance of the bank/cash journals' default accounts), bank transactions not reconciled,
draft payments, payments not matched with the bank (*Outstanding*), open receivable and open payable (residual of posted lines).
Each figure opens its filtered list; buttons *Transfer*, *Import Statement*, *Bank Dashboard*. Figures for Insight via `overview_figures()`.

## 4. Relations and buttons
- Payment ↔ paired payment: smart button *Transfer Pair* on the payment form (shown when set).
- Overview ↔ lists: each figure is a button to the filtered list; payments list/kanban/form/graph come from CE.
- No button duplicates CE's Confirm / Reset / Cancel on payments.

## 5. Views, search and filter (added where CE lacks them)
- Payments: filters *Internal Transfers* (`transfers_filter`), *Not Matched* already in CE (*Outstanding*); pivot view (CE has none) with amount by journal × month.
- Bank transactions (statement lines, all bank/cash journals): list (from `athera_bank_reconcile`), pivot + graph (CE cash-flow views), search with *Not Reconciled*, journal and month group-bys.

## 6. Menu tree
Keuangan → Overview · Bank & Cash (Bank Transactions, Import Statement, Reconcile, Internal Transfer, Bank Dashboard) ·
Payments (Customer Payments, Vendor Payments, Internal Transfers) · Reporting (Cash-flow Analysis) · Configuration (Bank & Cash Journals).
Invoicing keeps the *Register Payment* button on invoices/bills (CE).

## 7. Indonesian, market-ready
English source strings + `i18n/id.po`; manifest, icon, description page, `GUIDE.md`; `uninstall_hook` gives the moved menus back and re-activates the archived CE payment menus (checked: both modules uninstalled, menus back and active, bank menus' groups back to CE's, 0 xmlids left).

## Out of scope
Multi-currency transfers, cheque management, payment batches/SEPA-like files, cash-flow forecast (later).

## Checks (`make test`)
- Menus: root *Keuangan*; payments, import and reconcile menus under it; Finance User sees them, Accounting-only user does not see the root; uninstall hook restores parents.
- Access: Finance User opens every menu action; can run import + reconcile wizards; cannot open journal entries menu.
- 3a: transfer 1,000,000 bank A → bank B → two posted payments paired both ways, transfer account balance 0 and lines reconciled; same journal refused; amount ≤ 0 refused; no transfer account refused.
- 3b: overview figures = `search_count` / sums of the filtered lists; cash balance = sum of bank/cash default account balances.
- Views helper: payment list/form/pivot/graph/search and statement line list/pivot/graph/search load.
- Glue: CFO user has both managers' groups.
