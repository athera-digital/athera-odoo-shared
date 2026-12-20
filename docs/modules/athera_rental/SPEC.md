# athera_rental — SPEC

Phase 5 step B5 (`docs/PHASE5.md`, track B). Own app **Sewa** *(default)*: renting out equipment, vehicles, tools,
event gear, cameras, scaffolding: rental periods on the sales order, price per hour / day / week / month, availability
per product and per serial number, pick-up and return with stock moves, preparation time between rentals, late fees,
security deposit and damage. Enterprise has this in `sale_renting`; CE 20 has no rental feature at all. Defaults marked
*(default)* accepted by the owner 2026-12-20 ("ok default").

## 1. Existing Odoo first (CE 20, image `20.0-0.15.0`)
| CE already has | Used as |
|---|---|
| `sale.order` + lines (quotation, portal sign / pay, invoicing on ordered quantity, `sale_management` templates and optional products) | The rental order **is** a sales order with a rental period; invoices are CE invoices |
| `sale_stock` (`_action_launch_stock_rule` makes a delivery for storable lines) | Skipped for rental lines: rented items are never delivered to the customer, they move to a rental location and back |
| `stock` (`stock.location`, `stock.picking.type`, `stock.picking` / `stock.move` / `stock.move.line`, `stock.lot` serials, `qty_available`, `stock.quant`) | Pick-up and return are CE internal pickings (stock → *Disewa*, *Disewa* → stock or *Rusak*); serials on the move lines; items stay company assets (internal location, valuation unchanged) |
| `product.pricelist` | Applies a discount on top of the rental price (percentage / formula rules) |
| `account.move` (credit notes, `account.move.reversal`) | Deposit invoice and its refund; late and damage fees on normal invoices |
| `calendar` views (`web` calendar), `mail` (chatter, activities, templates), `portal` | Rental schedule, reminders, customer view of the rental period |

New models and reason: `athera.rental.price` (price per product per duration unit; CE pricelists price per quantity, not
per time), `athera.rental.schedule` (SQL view: one row per rented unit per order for the calendar and the utilisation
report). Fields on `sale.order`, `sale.order.line`, `product.template`, `res.company`, `stock.picking`; wizards
*Serah terima* (pick-up) and *Pengembalian* (return).

## 2. Users and access
Groups *(default)*: *Sewa / User* (implies *Sales / User: Own Documents Only* + *Inventory / User*: rental orders,
pick-up, return) and *Sewa / Manager* (implies *Sales / Administrator*: all orders, products and prices, settings,
reports, waive late fees). Record rules = CE sale / stock rules (company, salesperson). Portal: customer sees own rental
orders with period and status (CE `/my/orders`).

## 3. Features
### 3a. Rental products and prices
- `product.template` flag *Dapat disewa* (goods or services; goods normally storable and tracked by serial). Tab *Sewa*:
  price lines (duration *N* × hour / day / week / month → price), *Waktu persiapan* (hours blocked after each return),
  *Denda per hari* / *Denda per jam* (late fee; empty = the daily / hourly price), *Uang jaminan* (deposit per unit).
- Price of a line = cheapest combination of the product's price lines that covers the period *(default)*: e.g. day
  100,000, week 500,000 → 9 days = 1 week + 2 days = 700,000; the line shows the breakdown. A started unit counts as a
  whole unit after a grace time (company setting, default 1 hour). Pricelist discounts apply on top.
- Rental prices are before tax; PPN from the product taxes (jasa sewa = PPN like other services).

### 3b. Rental order
- *Sewa → Pesanan → Baru* (sales order with *Sewa* ticked): customer, *Ambil* (pick-up date-time) and *Kembali* (return
  date-time) for the whole order *(default: one period per order, like Enterprise)*; lines of rental products (quantity =
  units); duration shown in days / hours; changing the period re-prices the lines (until confirmed).
- Availability check on every rental line: units free for the period + preparation time = rentable stock − units on other
  confirmed rentals that overlap. Not enough → warning on the line and confirm refused *(default; company setting *Izinkan
  overbooking* lets managers confirm anyway)*. Serials can be reserved on the quotation (optional) and are checked the
  same way.
- Deposit: on confirm, one line *Uang jaminan sewa* (service product from data, no tax, income account = company
  *Akun uang jaminan* — a liability account set in settings; confirm is refused while deposits exist and the account is
  missing) = Σ unit deposit × quantity.
- Statuses (`athera_rental_status`): *Penawaran*, *Dipesan* (confirmed, nothing picked up), *Diambil* (some or all picked
  up), *Terlambat* (return time passed, not all returned; set by cron and on open), *Dikembalikan* (all returned),
  *Dibatalkan*. Per line: reserved, picked-up, returned quantities.

### 3c. Pick-up (*Serah terima* wizard)
Lines with units to pick up; per line quantity and serials (only free ones in stock; tracked products need one serial per
unit). Validate → CE internal picking *Serah sewa* (warehouse stock → company *Disewa* location) validated at once,
linked to the order; picked-up quantity and serials stored on the line; status *Diambil*. Early pick-up allowed; the
pick-up time on the order is not changed *(default)*. Prints *Tanda terima serah sewa* (PDF: customer, period, items +
serials, condition note, deposit, signature boxes).

### 3d. Return (*Pengembalian* wizard)
Lines with units out; per line returned quantity, serials (must be the ones picked up), damaged quantity, damage fee and
note. Validate → CE internal picking *Kembali sewa* (*Disewa* → stock; damaged units → company *Rusak* location);
returned quantity stored; status *Dikembalikan* when all are back. Late return: late duration beyond grace × the line's
late fee (per hour when late < 1 day, else per day, rounded up) added as a line *Denda keterlambatan* *(default:
automatic, managers may untick)*; damage fees as a line *Biaya kerusakan*. Deposit: *Kembalikan uang jaminan* (default on)
→ credit note of the deposit invoice minus nothing (fees are invoiced separately so the customer sees both). Prints
*Tanda terima pengembalian*.

### 3e. Preparation time and schedule
After a return, units stay blocked for the product's preparation hours in the availability check. *Jadwal* = calendar of
`athera.rental.schedule` (per order line × product / serial, from pick-up to return + preparation, colour per status),
filters *Akan diambil hari ini*, *Akan kembali hari ini*, *Terlambat*; list grouped by product / serial.

### 3f. Reminders
Cron hourly: flags late orders (status *Terlambat*, activity for the salesperson). Optional e-mail template *Pengingat
pengembalian* the day before the return *(default: off)*; button *WhatsApp* opens a `wa.me` link with the reminder text.

## 4. Relations and buttons
Rental order → pick-ups and returns (CE pickings, smart button *Transfer*), invoices (CE), deposit credit note; product →
rental orders, schedule; serial (`stock.lot`) → rental history; customer → rental orders (smart button). `depends`:
`sale_stock`, `sale_management` (CE only). No dependency on `athera_sale_recurring` (recurring rental = Subscriptions).

## 5. Views, search and filter
- `sale.order` (rental): kanban by status, list (customer, pick-up, return, status, total, deposit, salesperson), form
  with period + status badge + buttons *Serah terima*, *Pengembalian*, *Cetak*; search: filters per status, *Ambil hari
  ini*, *Kembali hari ini*, *Terlambat*, group-bys customer / salesperson / status / pick-up month.
- Schedule: calendar + list + pivot; utilisation pivot / graph (rented hours ÷ available hours per product and month).
- Product form tab *Sewa*; settings block *Sewa* (grace time, overbooking, deposit account, rental and damaged locations
  per company — created on install).
- Menus: *Sewa → Pesanan* (Pesanan sewa, Penawaran, Jadwal), *Produk*, *Laporan* (Analisis sewa, Utilisasi),
  *Konfigurasi* (Pengaturan, Produk sewa).

## 6. Dashboard
App home = rental kanban with header counts (pick-ups today, returns today, late). `overview_figures()` per company for
Insight: active rentals, pick-ups today, returns today, late orders, utilisation this month (%), rental revenue this month,
deposits held.

## 7. Indonesian / market-ready
Durations and prices in IDR without decimals; dates `dd/mm/yyyy HH:MM` in Asia/Jakarta; PPN from product taxes; PPh 23
(2 % on equipment rental withheld by corporate customers) is the customer's withholding: noted on the invoice only by the
existing CE withholding setup, no automation *(default)*. English source strings + `i18n/id.po`; manifest complete,
`static/description/` (icon, `index.html`), `GUIDE.md`; clean uninstall (fields dropped, locations / picking types
archived, not deleted, when they hold stock moves).

## 8. Out of scope
Online shop rental, service / labour rental with planning, property rental (PPh final 10 %, Phase 6 hospitality),
recurring rentals (use `athera_sale_recurring`), several periods in one order, delivery and collection fees by distance,
insurance, Gantt view (CE has none; calendar instead), e-signature (signature boxes on the PDF).

## Checks (`make test`)
Price: day / week combination (9 days = 1 week + 2 days), hours under one day, grace time, pricelist discount on top;
changing the period re-prices quotation lines; availability: overlapping confirmed rentals reduce free units, preparation
time blocks the next rental, back-to-back after preparation allowed, confirm refused when short, allowed with overbooking
for managers; serial availability; confirm adds the deposit line (liability account) and makes **no** delivery; pick-up
wizard moves units stock → *Disewa* with serials, status *Diambil*, stock on hand unchanged in valuation (internal);
picking a serial already out refused; return wizard moves back, damaged units to *Rusak* + damage fee line, status
*Dikembalikan*; late return adds the late fee (hours vs days, waived by a manager); deposit credit note equals the
deposit invoice; cron flags *Terlambat*; schedule view rows and utilisation figures; receipts PDF render; portal shows
the period; company isolation; view helper (list / form / kanban / calendar / pivot / graph / search load, menus open as
Sewa User), overview figures; clean uninstall.
