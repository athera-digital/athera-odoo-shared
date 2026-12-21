# athera_rental_fleet — SPEC

Phase 6 step R.1 (`docs/PHASE6.md`, track R, gaps 1, 2, 4). Glue between `athera_rental` (B5) and CE `fleet`
(+ `hr` for drivers): car / motorbike rental with or without driver. Depends `athera_rental`, `fleet`, `hr`;
`auto_install: True` (installs when `athera_rental` and `fleet` are both installed; `hr` comes with `fleet`'s menu users
anyway). No own menu root: adds to *Sewa* and to the vehicle form. Defaults marked *(default)* wait for the owner.

## 1. Existing Odoo first (CE 20, image `20.0-0.18.0`)
| CE / Athera already has | Used as |
|---|---|
| `fleet.vehicle` (plate, model, `odometer` + `fleet.vehicle.odometer` log, `state_id`, `fuel_type`, `log_services`, `log_contracts` with `expiration_date` + reminders, costs) | The vehicle master; no own vehicle model |
| `fleet.vehicle.log.contract` | STNK (pajak tahunan + 5-year plate), KIR, insurance = contracts with an expiry date (contract types from data: *STNK*, *KIR*, *Asuransi*) |
| `fleet.vehicle.log.services` (state new / running / done) | A running service blocks the vehicle |
| `athera_rental`: rental products tracked by serial, `_athera_free_units`, `_athera_busy_lots`, pick-up / return wizard, late fee lines via `_athera_add_line` | One serial = one vehicle; availability, wizard and fee lines are extended, not copied |
| `hr.employee` + `hr.employee.category` | Drivers = employees tagged *Sopir* (tag from data) |

New fields only: `fleet.vehicle.athera_lot_id` (one-to-one with `stock.lot`), product km / fuel settings, odometer
log fields (`athera_sale_line_id`, event pick-up / return, fuel, km driven), driver fields on the order, company *driver
hours*. No new stored business model; transient wizard models for the vehicle lines of the pick-up / return wizard and
for *Buat unit sewa*. Driver bookings are read from confirmed orders (same approach as rental availability).
*(As built in R.2.)*

## 2. Users and access
No new group. *Sewa / User* reads vehicles (`fleet.fleet_group_user` implied *(default)*), logs odometers through the
wizard; *Sewa / Manager* edits vehicle links, product km / fuel / driver prices, waives extra-km / fuel / overtime fees.
Record rules = CE fleet + sale company rules.

## 3. Features
### 3a. Vehicle link
- Vehicle form: field *Unit sewa* (serial of a rental product, same company, used by one vehicle only — SQL unique +
  company check); smart buttons *Sewa* (orders of that serial) and utilisation % this month (from
  `athera.rental.schedule`). Serial form shows its vehicle. Button *Buat unit sewa* on a vehicle creates the serial
  (name = plate) on a chosen rental product and puts it in stock (inventory adjustment) *(default)*.
- Not available (treated like a busy serial and one unit less in `_athera_free_units` for the overlap): vehicle with a
  service in state *running* (or *new* dated inside the period), or a *STNK* / *KIR* / *Asuransi* contract that expires
  before the return date, or vehicle archived / written off. Order line shows the reason. Insurance missing is a
  warning, not a block *(default)*.

### 3b. Km and fuel
- Product tab *Sewa*: *Km termasuk per hari* (0 = unlimited), *Harga per km lebih*, *Biaya BBM per 1/8 kurang*.
- Pick-up wizard: per vehicle odometer (default = last fleet odometer, must not be lower) and fuel level (0/8 … 8/8,
  default 8/8). Return wizard: odometer (≥ pick-up) and fuel level. Each value writes a `fleet.vehicle.odometer` log
  (date = wizard date, driver = customer, linked to the sale line, with fuel level and km driven).
- On return: extra km = (km driven − km included × rented days) × price; fuel short = (pick-up level − return level) ×
  fee; each as a fee line *Kelebihan km* / *Kekurangan BBM* (kind `fee`, taxed like the product). Wizard tick
  *Tagih kelebihan km / BBM* (default on; only managers may untick = waive, logged in chatter) — same pattern as the
  late fee.
- Receipt PDFs (*Tanda terima serah sewa* / *pengembalian*) show plate, odometer and fuel.

### 3c. With driver (*dengan sopir*)
- Order field *Dengan sopir* (per order *(default: one period per order already)*), *Sopir* (employees tagged
  *Sopir*, several allowed for several vehicles), driver product (service, price per day; from data *Jasa sopir*,
  editable) added as a line = days × drivers on confirm *(default: automatic, like the deposit line)*.
- Driver not double-booked: confirm refused when a driver is on another confirmed rental overlapping the period
  (managers may override only with *Izinkan overbooking*).
- Overtime: company setting *Jam kerja sopir per hari* (default 12) and the price of service product *Lembur sopir per
  jam* (data); at the final return hours = returned − pick-up − (days − 1) × 24 h − 12 h, × drivers → line *Lembur
  sopir* (waivable). Out-of-town allowance and meals = manual
  lines.
- Driver schedule: calendar of drivers per order (from the orders, no own model).

## 4. Relations and buttons
Vehicle ↔ serial ↔ product; order → vehicles (smart button *Kendaraan*); vehicle → rentals, odometer logs, services,
contracts; employee (driver) → rentals (smart button). Overview card *Armada*: vehicles available today / out on rent /
in service / documents expiring in 30 days.

## 5. Views, search and filter
Vehicle list + kanban: rental status (tersedia / disewa / servis / dokumen habis) as a badge. Filters: *Dokumen habis
30 hari*, *Sedang disewa*, *Servis*. Rental orders: filter *Dengan sopir*, group by driver. Pivot of km driven and fee
lines per vehicle per month.

## 6. Indonesian / market-ready
Km and IDR without decimals; fuel in eighths (*1/8*); contract types STNK / KIR / Asuransi from data (noupdate,
renamable). PPh 23 on vehicle rental and on driver service as in `athera_rental` (noted only). English source +
`i18n/id.po`; manifest, icon, `index.html`, `GUIDE.md`; clean uninstall (fields dropped, data contract types kept if
used).

## 7. Out of scope
GPS / telematics, fuel-card import, traffic-fine (ETLE) lookup, online booking, e-KTP / SIM verification (owner
"ok default" PHASE6 R5); driver payroll comes from `athera_payroll` unchanged (no automatic driver-fee share).

## Checks (`make test`)
Serial ↔ vehicle unique and same company; running service, expiring STNK / KIR before return and archived vehicle make
the serial unavailable and reduce free units, back available after; odometer lower than last refused; pick-up and
return write odometer logs; extra km (included km × days) and fuel short fees, waive only by manager; driver line on
confirm, driver double-booking refused, overtime beyond 12 h/day; receipts render with plate / km / fuel; overview
figures; company isolation; view helper (vehicle / order views load as Sewa User); clean uninstall.
