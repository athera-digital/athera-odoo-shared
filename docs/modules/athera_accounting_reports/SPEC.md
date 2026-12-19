# athera_accounting_reports — SPEC

Phase 5 step A3 (accounting half; `docs/PHASE5.md`). Reports for the Accounting app (`athera_accounting`).

## 1. Existing Odoo first
| CE has | Used as |
|---|---|
| Menus *Statement Reports* and *Taxes & Fiscal* (empty folders in CE; moved to Akuntansi by A1) | Parents of the two new menus |
| `account.move.line.tax_line_id`, `tax_base_amount`; `account.tax.type_tax_use`, `tax_group_id` | Tax summary source |
| Liquidity: `asset_cash` accounts, journals' default accounts, outstanding receipt/payment accounts (payment method lines), suspense accounts | Cash-flow sections |
| Cash-flow *analysis* `account.action_account_cashflow_analysis` (statement lines only) | Kept in Finance; our statement covers every liquidity movement |

## 2. Access
Accounting App User: run the cash-flow statement, read the tax summary. Multi-company rule on the tax summary.

## 3. Features
- **Cash-flow Statement** (direct method, wizard + transient lines): liquidity = bank/cash/credit journal default accounts, `asset_cash`
  accounts and outstanding payment accounts. For every posted entry in the period that touches liquidity, its other lines sum exactly
  to the cash movement and are reported by account type: investing (fixed, non-current assets), financing (equity, retained, current-year
  earnings, non-current liabilities), unreconciled (journal suspense accounts), operating (everything else). Entries made only of liquidity
  lines (transfers, payment ↔ bank matching) move no cash. Result form: opening cash, sections, net change, closing cash
  (opening + net change = closing), lines per account with drill-down to journal items; lines in list / pivot / graph.
- **Tax Summary** (`athera.accounting.tax.summary`, SQL view of posted tax lines): tax amount = credit − debit (output positive, input
  negative, total = net tax payable), tax base with the same sign; pivot by tax type × tax × month, graph per month, list with document
  button; filters output / input / date; group by tax, tax group, type, month. Generic for any country; PPN is a tax group of `l10n_id`.

## 4. Out of scope
Indirect-method cash flow, e-Faktur / SPT forms (existing `l10n_id_efaktur_coretax`), cash-basis tax.

## Checks (`make test`)
Cash flow with capital in (financing), equipment purchase (investing), customer payment (operating), unreconciled bank line, bank → cash
transfer (excluded): sections exact, opening + net change = closing, line drill-down = journal items; tax summary = invoice tax and −bill
tax, bases signed; views load; menus under Akuntansi. Uninstall: 0 xmlids, SQL view dropped.
