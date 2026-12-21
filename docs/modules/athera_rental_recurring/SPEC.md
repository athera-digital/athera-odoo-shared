# athera_rental_recurring — SPEC

Phase 6 step R.1 (`docs/PHASE6.md`, track R, gap 3). Glue between `athera_rental` (B5) and `athera_sale_recurring`
(B4): long rentals (*kontrak bulanan*, e.g. a car leased to a company for 12 months) billed every month while the unit
stays blocked for the whole contract. Depends `athera_rental`, `athera_sale_recurring`; `auto_install: True`.
Works for vehicles (with `athera_rental_fleet`) and for equipment. Defaults marked *(default)* wait for the owner.

## 1. Existing Odoo first
| Already has | Used as |
|---|---|
| `athera_sale_recurring`: confirmed `sale.order` with `athera_plan_id`, start / end date, minimum term, period invoices, renewal, close, MRR | The contract **is** a subscription order; invoicing, renewal and MRR unchanged |
| `athera_rental`: `athera_is_rental`, pick-up / return date-time, availability (`_athera_booking_intervals`), serial reservation, pick-up / return wizard, deposit line | The same order is also a rental: period = contract start → end |
| `athera.recurring.price` (price per plan per product) | Monthly contract price of the rental product (beats the hour / day / week / month rental price lines) |

No new model. Fields: `sale.order.athera_rental_contract` (computed: rental and subscription), serial-swap log lines in
chatter.

## 2. Features (as built in R.2)
- *Sewa → Pesanan → Baru*, tick *Sewa* and choose a plan: pick-up = start date 08:00 local, return = end date
  (start + minimum term − 1 day) 17:00; open-ended plan (min term 0) → return 31/12/2099 17:00 = blocked until closed;
  duration shows *Kontrak sampai dd/mm/yyyy* / *Kontrak tanpa batas waktu*.
- The rental product must be *Berulang* with a price for the plan (confirm refused otherwise); the line price is the
  plan price, invoice lines come only from the recurring engine (one per period), never from the rental price.
- Availability: the unit is blocked from start to end. Automatic renewal (daily job extends the end date) moves the
  return date; if the unit is booked after the old end the chatter gets a warning. Manual renewal: the renewal quotation
  is **not** a rental (only invoices, no delivery, no pick-up); confirming it moves the original contract's return date
  to the new end and is refused when the unit is booked after the old end. The units stay out on the original order.
- Early close (close date) moves the return date to the close date 17:00; the unit is returned with the return wizard.
- Deposit line: invoiced with the first period invoice; refunded at the final return as in `athera_rental`.
- Late / damage / km / fuel fees at the final return are one-off lines (CE *Create Invoice* or next period invoice).
- *Ganti unit* wizard (while picked up): unit out → stock, a free unit of the same product → out on the same line
  (two validated internal transfers), reserved / out serials updated, chatter logs date, units, reason and transfers.
  The schedule keeps one row per line (no split per unit).

## 3. Out of scope
Price changes mid-contract other than the recurring change order (upsell / downsell already in B4); several products
with different periods on one contract.

## Checks (`make test`)
Contract order confirm blocks the serial for N months and invoices the first period with the deposit; next period
invoice by the recurring cron; overlapping rental refused for that serial; renewal extends the block; early close frees
the unit after the close date; serial swap keeps one line and moves availability; final return refunds the deposit and
puts fees on a one-off invoice; company isolation; clean uninstall.
