# athera_hotel — SPEC

Phase 6 step H (`docs/PHASE6.md`, hospitality vertical). Own app **Hotel** *(default)* for small hotels, guest houses,
villas and homestays (one property per company, up to ~60 rooms): room types and rooms, reservations with availability
per night, check-in with guest registration, check-out, folio, housekeeping, night audit, occupancy / ADR / RevPAR, the
foreign-guest list for Imigrasi (APOA), PBJT jasa perhotelan. CE 20 and Enterprise have no hotel feature. Build defaults
accepted by the owner 2026-12-20 ("ok default", DECISIONS); choices marked *(default)* accepted by the owner
2026-12-20 ("ok default" on this SPEC).

## 1. Existing Odoo first (CE 20, image `20.0-0.17.0`)
| CE / Athera already has | Used as |
|---|---|
| `product.template` (service, list price, taxes, income account), `product.pricelist` (date ranges, per customer, min. quantity) | A **room type is a service product** with *Tipe kamar* ticked; price per night = sales price; seasons, weekend and corporate rates = pricelist rules |
| `sale.order` + lines (quotation, confirmation e-mail, portal, down payment, invoicing on delivered quantity, `sale_management`) | The **folio is a sales order** (build default 2): one per reservation; room lines are invoiced on nights delivered by the night audit; extras are normal lines |
| `account.move`, `account.payment`, down payment wizard (`sale.advance.payment.inv`) | Deposit at booking / check-in, final invoice, payment at check-out, invoice to a company (city ledger = the company's receivable) |
| `athera_fnb` PBJT tax (`res.company.action_athera_create_pbjt_tax`, `account.tax.athera_is_pbjt`) + PBJT recap | PBJT jasa perhotelan on room types and extras (build default 3); one PBJT recap per company covers food / drink and rooms |
| `athera_l10n_id_pph_final` (via `athera_fnb`) | PPh Final 0.5 % on hotel turnover for UMKM |
| `res.partner` (company / individual, country, `parent_id`), `res.country` | Guest and booker; nationality = `country_id`; the travel agent or corporate customer is the folio's invoice address |
| `mail` (chatter, activities, templates), `portal` | Reservation history, housekeeping activities, confirmation e-mail, guest sees the folio on `/my/orders` |
| `point_of_sale` + `pos_restaurant` (optional, glue `athera_hotel_pos`) | Restaurant / room service order *Tagih ke kamar* → appears on the guest's folio |

New models and reason:
- `athera.hotel.room` — a physical room (number, floor, room type, housekeeping status). CE has nothing that is one unit
  of a service with its own status; `stock.lot` is for storable goods.
- `athera.hotel.stay` — one room (or room type, before assignment) for one period inside a reservation, with guests and
  status. A sale order line cannot hold the per-room status, guests and night-by-night posting.
- `athera.hotel.room.block` — room out of order for a date range (blocks availability).
- `athera.hotel.audit` — one night audit per company and hotel date (what was posted, no-shows), so a night is never
  posted twice.
- `athera.hotel.night` — SQL view, one row per stay per night (occupied room-nights) for availability, occupancy, ADR,
  RevPAR.
Fields on `product.template`, `sale.order`, `sale.order.line`, `res.partner`, `res.company`; wizards *Check-in*,
*Check-out*, *Audit malam*.

## 2. Users and access
Groups *(default)*: *Hotel / Resepsionis* (implies *Sales / User: All Documents*: reservations, check-in / out, folio,
payments via the sales flow, housekeeping board), *Hotel / Housekeeping* (room board and room status only, no folio
amounts), *Hotel / Manager* (implies Resepsionis + *Sales / Administrator*: room types, rooms, rates, settings, night
audit, overbooking, no-show waiver, reports). Record rules per company. Guest ID data (ID number, passport, birth date)
readable by Resepsionis and Manager only (field groups).

## 3. Features
### 3a. Room types, rooms, rates
- Room type = service product, *Tipe kamar* ticked: capacity (adults, children), extra-bed price, PBJT tax pre-filled
  from the company PBJT tax, invoicing policy *delivered* (forced). Price per night = sales price; pricelist rules for
  seasons / weekend / corporate *(default: one price per night for the whole stay, taken from the arrival date's
  pricelist rule; per-night repricing out of scope)*.
- Room: number, floor, room type, features (tags), housekeeping status *Bersih* / *Kotor* / *Diperiksa*, active.
  *Rusak* = an open `athera.hotel.room.block` (date from–to, reason) which removes the room from availability.

### 3b. Reservation (folio)
- *Hotel → Reservasi → Baru* = sales order with *Hotel* ticked: booker (customer), guest name(s), arrival and departure
  date (dates, check-in / check-out times from settings, default 14:00 / 12:00), source (*Walk-in*, *Telepon / WA*,
  *OTA*, *Travel agent*, *Korporat*, *Website*), OTA / agent name and commission % (memo only, no API — build default 5),
  invoice address (company for city ledger), special request.
- Stays: lines *Kamar* (room type, optional room, adults, children, extra bed). Each stay creates / updates one sale order
  line (room type product, quantity = nights, price from the pricelist). Changing dates re-prices lines while quotation.
- Availability per room type and night = active rooms of the type − blocked − stays (assigned or not) that overlap;
  assigning a room checks that room for the nights. Not enough → warning and confirm refused *(default; managers may
  confirm an overbooking per room type, never a double booking of one room)*.
- Status of the reservation (`athera_hotel_status`, from its stays): *Penawaran*, *Dikonfirmasi*, *Check-in*
  (≥ 1 stay in house), *Check-out* (all out), *No-show*, *Dibatalkan*. Deposit = CE down payment invoice.
- *Konfirmasi* sends the booking confirmation (e-mail template + PDF) and offers a `wa.me` link with the text.
- Cancel: CE cancel; cancellation fee by hand (line) *(default: no automatic policy)*.

### 3c. Check-in (wizard, per stay)
Allowed from the hotel date = arrival (early check-in by hand). Room: only free rooms of the type for the nights, *Bersih*
or *Diperiksa* status preferred (a dirty room asks for confirmation). Guest registration per stay: main guest (partner),
ID type (KTP / Paspor / SIM / Lainnya), ID number, nationality, birth date; passport number required for a foreign guest
(nationality ≠ company country); scan / photo as attachment. Optional deposit (down payment). Stay → *Check-in*, room
occupied. Prints *Kartu registrasi tamu* (PDF, signature box).

### 3d. Folio, extras, charge to room
- Extras on the folio: any sale product (minibar, laundry, transport, extra bed) as lines; *Tambah tagihan* button on the
  stay adds a line with the stay's room in the description.
- Glue `athera_hotel_pos` (auto-install with `point_of_sale`): POS payment method *Tagih ke kamar* (CE *Customer Account*
  type, customer required) limited to in-house guests; in POS the cashier picks the room, the guest becomes the customer.
  Revenue and PBJT stay in the POS session (booked once); the folio shows the linked POS orders and their open balance
  *(default)*, and check-out collects them together with the folio invoice.

### 3e. Night audit (wizard, per company)
Runs for the company *hotel date* (field on the company, starts at install date): for every stay in house that night,
adds one delivered night to its room line (`qty_delivered`) — so only stayed nights are invoiced; stays with arrival =
hotel date and not checked in → *No-show* (optional no-show fee line = first night, waivable by managers *(default: on)*);
writes the `athera.hotel.audit` record (nights posted, room revenue, no-shows, occupancy) and moves the hotel date + 1.
Refused if the date was already audited or is in the future; departures due and not checked out are listed as warnings.

### 3f. Check-out (wizard, per stay or reservation)
Shows nights posted, extras, POS charges, deposits, balance. *Tagih & bayar*: creates the final invoice (CE delivered
quantities, deposit deducted), registers the payment (journal chosen: cash, bank, QRIS statis) and reconciles the folio
invoice + POS customer-account lines. Check-out refused with an open balance unless the invoice address is a company
(city ledger) *(default)*. Late check-out by hand (extra line). Stay → *Check-out*; room → *Kotor* + housekeeping
activity.

### 3g. Housekeeping
Room board (kanban by floor, colour per status: Bersih, Kotor, Diperiksa, Rusak, Terisi), filters *Akan check-in hari
ini*, *Check-out hari ini*; housekeepers change status from the card; *Diperiksa* only by Manager *(default)*. Daily list
PDF (rooms to clean).

### 3h. Foreign guests (APOA)
List *Tamu asing*: stays with a foreign main guest — name, nationality, passport number, birth date, arrival,
departure, room — filter *Belum dilaporkan* / per date, XLSX export, *Tandai sudah dilaporkan* (date + user). The
manager reports in the Imigrasi APOA application within 1 × 24 h of check-in (UU 6/2011 art. 72 as amended by
UU 63/2024); no API.

## 4. Relations and buttons
Reservation (sale order) ↔ stays (smart button *Kamar*), invoices / down payments (CE), POS orders (glue, smart button),
night audits; room ↔ stays, blocks, housekeeping activities; room type (product) ↔ rooms, stays; guest partner ↔ stays
(smart button *Menginap*); audit ↔ stays posted. `depends`: `sale_management`, `athera_fnb`. Glue `athera_hotel_pos`:
`athera_hotel`, `point_of_sale` (auto-install).

## 5. Views, search and filter
- Reservation: list (number, booker, arrival, departure, nights, rooms, source, status, total, balance), form with stays
  tab + header buttons *Konfirmasi*, *Check-in*, *Check-out*, *Batalkan*, kanban by status; calendar by arrival.
- Stays: *Papan kamar* = calendar / list per room × night (rooms as rows via group-by), list, pivot, graph.
- Room: kanban board (housekeeping), list, form. Night audit: list + form (read-only after run). Night view: pivot / graph
  (occupancy %, ADR, RevPAR per day / month / room type / source).
- Search: guest, booker, room, reservation number; filters *Tiba hari ini*, *Berangkat hari ini*, *Menginap*,
  *No-show*, *Tamu asing*, period; group-by source, room type, status, arrival month.
- Menus: *Hotel → Front office* (Reservasi, Papan kamar, Tiba / Berangkat / Menginap), *Housekeeping*, *Laporan*
  (Okupansi, Pendapatan kamar, Tamu asing, Audit malam), *Konfigurasi* (Pengaturan, Tipe kamar, Kamar, Sumber).

## 6. Dashboard
App home = front-office overview: arrivals / departures / in-house today, free rooms tonight per type, occupancy tonight,
dirty rooms, foreign guests not yet reported. `overview_figures()` per company for Insight: occupancy today and this
month, ADR and RevPAR this month, room revenue this month, arrivals / departures today, open city-ledger balance.

## 7. Indonesian / market-ready
Amounts IDR without decimals; dates `dd/mm/yyyy` in the company timezone (Asia/Jakarta default). PBJT jasa perhotelan:
the base is the amount paid by the guest (UU 1/2022 HKPD art. 50 ff., checked 2026-12-20), rate per regional regulation, max
10 %; long-stay rentals of more than one month are not hotel services — the reservation warns when nights > 30.
PPN for PKP hotels from product taxes (the company chooses PBJT or PPN per its status). English source strings +
`i18n/id.po`; manifest complete, `static/description/` (icon, `index.html`), `GUIDE.md`; no hard-coded company values;
clean uninstall.

## 8. Out of scope (build default 5)
OTA / channel-manager API, online booking engine, door locks / key cards, rate per night that changes inside one stay,
group blocks / allotments, multi-property in one company, deposit refund automation, loyalty, spa / event packages,
service-charge distribution (payroll component in `athera_payroll`).

## Checks (`make test`)
Room type forces delivered invoicing and PBJT tax; availability: overlapping stays and an open block reduce free rooms,
back-to-back (departure = next arrival) allowed, confirm refused when short and allowed as manager overbooking per type,
**a room never double-booked**; date change re-prices the quotation; check-in assigns only a free room, requires passport
for a foreign guest; night audit adds one delivered night per in-house stay, refuses the same date twice, marks no-shows
with the fee (waivable); check-out: final invoice = delivered nights + extras − deposit, refused with a balance unless city
ledger, room → *Kotor*; glue: POS *Tagih ke kamar* only for in-house guests, POS order listed on the folio and settled at
check-out, revenue booked once; PBJT on room nights in the PBJT recap; occupancy / ADR / RevPAR from a fixed set of stays;
APOA list + XLSX; access (housekeeping cannot read amounts or ID numbers); company isolation; view helper (list / form /
kanban / calendar / pivot / graph / search load, menus open as Resepsionis), overview figures; clean uninstall.

## Build notes (H.2, 2026-12-20)
Where the build differs from the text above, and why:
- **City ledger** is a field on the reservation (*City ledger*), default on for source *Korporat* / *Travel agent* or an
  invoice address that Odoo counts as a company — Odoo 20 computes `res.partner.is_company` from the NPWP, so "invoice
  address is a company" alone is not reliable.
- **Room type taxes**: a new room type gets the company PBJT tax *instead of* the default sales tax (a PKP hotel adds PPN
  by hand), so PBJT is not stacked on a default PPN.
- **POS charge to room**: the cashier picks the in-house guest as the customer (CE customer search); the server refuses
  anyone not checked in and links the order to the stay. No room picker in the POS screen (no POS JavaScript).
  POS charges are paid by the guest at check-out even when the folio is city ledger; if the POS session is still open
  the check-out payment is a credit that settles the receivable when the session closes.
- **Source** is a fixed selection (walk-in, telepon / WA, OTA, travel agent, korporat, website); no *Sumber* menu.
- **Reports** (`athera.hotel.night`, `athera.hotel.daily`) are query models (`_table_sql`), not database views.
