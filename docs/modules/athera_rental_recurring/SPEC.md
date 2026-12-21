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

## 2. Features
- *Sewa → Pesanan → Baru*, tick *Sewa* and choose a plan (plan of N months): pick-up = start date 08:00 local *(default)*,
  return = end date (start + minimum term) 17:00; the rental price breakdown is replaced by the plan price per period;
  invoice lines come from the recurring engine (one per period), never from the rental price.
- Availability: the unit is blocked from start to end (and to the renewed end when renewed: renewal extends the return
  date); closing the contract early sets the return date to the close date. Open-ended plan (min term 0) blocks until
  closed *(default)*.
- Deposit line: invoiced once with the first period invoice; refunded on the final return as in `athera_rental`.
- Late / damage / km / fuel fees at the final return go on a one-off invoice (CE invoice of the delivered fee lines).
- Replacement unit (*Ganti unit*) wizard: during service the reserved serial is swapped for a free one of the same
  product from a date; the order keeps one line, chatter logs from / to / date, both serials' schedules split at that
  date *(default: same product only)*.

## 3. Out of scope
Price changes mid-contract other than the recurring change order (upsell / downsell already in B4); several products
with different periods on one contract.

## Checks (`make test`)
Contract order confirm blocks the serial for N months and invoices the first period with the deposit; next period
invoice by the recurring cron; overlapping rental refused for that serial; renewal extends the block; early close frees
the unit after the close date; serial swap keeps one line and moves availability; final return refunds the deposit and
puts fees on a one-off invoice; company isolation; clean uninstall.
