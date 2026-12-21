# athera_plantation — SPEC

Phase 6 step P.1 (`docs/PHASE6.md`, track P, gaps 1–8). Smallholder groups and small estates (*kebun sawit, karet,
kopi*): blocks, harvest and field work per block and worker, piece-rate, purchase of crop from plasma / smallholder
farmers over the weighbridge, delivery to the mill (PKS) or buyer, immature plantation (TBM) cost. Own app **Perkebunan**.
Depends `stock`, `purchase`, `sale_management`, `analytic`, `hr`, `athera_asset`. Glue `athera_plantation_payroll`
(depends `athera_plantation`, `athera_payroll`; `auto_install: True`) sends piece-rate to payroll (gap 3). Defaults owner "ok default"
2026-12-22 (`docs/DECISIONS.md`).

## 1. Existing Odoo first (CE 20, image `20.0-0.19.0`)
| CE / Athera already has | Used as |
|---|---|
| `stock` (product in kg, locations, receipts, deliveries, internal transfers, scrap) | Crop (TBS, lateks / ojol, kopi cherry) = storable product in kg; harvest = receipt into the estate location; field material = consumption from stock |
| `purchase` (vendor bills from PO), `account` | Plasma / smallholder purchase = one PO per farmer per period, received and billed from weighbridge tickets |
| `sale_management` + delivery orders | Sale to the mill / buyer = sale order; each truck trip = one delivery; invoice on mill net |
| `analytic` (plans, accounts, distribution on move / stock lines) | One analytic account per block in plan *Blok kebun*; all block cost and revenue carries it |
| `hr.employee`, `hr.department`, `hr.employee.category` | Workers (pemanen, perawatan, mandor) = employees tagged by role; afdeling may map to a department |
| `athera_payroll` (B6): *Payslip Input* components, daily TER, monthly runs | Piece-rate amount per worker per month = payslip input via the glue |
| `athera_asset` (A5): asset with cost, start date, months, fiscal group | Block turning mature (TM) = asset with its accumulated TBM cost |
| `athera_budget` | Yield and cost per block vs budget |
| `fleet` (optional, not a dependency) | Trucks are free text plate + driver on tickets *(default)*; no fleet link |

New business models only for what CE has no equivalent of: estate / afdeling / block, harvest sheet + lines, work order
+ lines, piece-rate rule, weighbridge ticket, crop settings. No parallel stock, purchase, sale or cost ledger.

## 2. Users and access
Groups *(default)*: *Perkebunan / Mandor* (own harvest sheets and work orders, no prices or wages), *Perkebunan /
Krani timbang* (weighbridge tickets, implies *Purchase / User* and *Inventory / User*), *Perkebunan / Manager* (implies
both + *Purchase / Manager*, *Sales / User*: estate structure, piece-rate rules, prices, confirm sheets, send to payroll,
TBM → TM, reports). Record rules per company; a mandor sees only sheets where they are mandor *(default)*.

## 3. Features
### 3a. Estate structure
- Estate = one per company (company setting *Kebun*), afdeling (code, name, manager / asisten), block (code unique per
  company, afdeling, crop, area ha, planting year, tree count, density computed, status TBM / TM / Replanting /
  Non-aktif, average bunch weight kg for TBS, *basis* override). Creating a block creates its analytic account (plan
  *Blok kebun*, name = code); archiving the block archives it.
- Crop settings (*Tanaman*: Kelapa sawit, Karet, Kopi; user may add): crop product (kg), unit of count (janjang / pohon
  / none), years to maturity (sawit 3, karet 5, kopi 3 *(default)*), default basis.

### 3b. Harvest sheet (*Buku Kerja Mandor — panen*)
- One sheet per mandor per date (SQL unique). Lines: worker, block (TM only), janjang (count crops), kg (entered or
  computed = janjang × average bunch weight of the block), brondolan kg (sawit loose fruit, optional), quality
  deductions (buah mentah, tangkai panjang: count × fixed penalty) *(default)*.
- *Konfirmasi* (Manager): one stock receipt per sheet into the estate location, a move line per block with the block
  analytic; kg = sum of lines. *Batalkan* reverses the receipt (only before the crop was delivered or invoiced).
- Piece-rate result per line (3d) shown read-only.

### 3c. Field work order (*perawatan*)
- Work order per block and date: type (pemupukan, semprot, piringan, pruning, sensus, tanam, lainnya), workers × HK
  (hari kerja) or quantity for piece-rate types, materials (product, qty, or dosage per tree / ha → qty computed) issued
  from stock with the block analytic on *Selesai*. Labour cost per block = HK × company daily rate (estimate, for the
  report only; the real wage comes from payroll) *(default)*.

### 3d. Piece-rate (*premi / borongan*)
- Rule per crop × work type: *basis* (kg or janjang per day), daily wage paid when basis is met (else pro rata *(default)*),
  rate per kg / janjang above basis, optional second tier above 2× basis, penalties per quality deduction.
- Computed per worker per day from confirmed sheets (and piece-rate work orders); monthly view *Rekap premi* per worker.
- Glue: button *Kirim ke Payroll* on a period: for each worker, sets payslip input *Premi panen* (and *Upah borongan*) on
  the draft payslips of the payroll run of that month — replaces the previous amount, never adds twice; refused on a
  confirmed payslip.

### 3e. Weighbridge ticket (*tiket timbang*)
- Type *Masuk* (purchase from a farmer) or *Keluar* (delivery to mill / buyer). Fields: number (sequence), date/time in /
  out, partner, crop, truck plate, driver, gross, tare, net = gross − tare, sortasi % and kg, net after sortasi, price per
  kg (*Masuk*: from the price list of the period), photo / attachment.
- *Masuk* confirm: receipt on the farmer's PO of the period (PO created if missing, price = period price), received qty
  = net after sortasi. Farmers = vendors tagged *Petani plasma* / *Petani swadaya* (with optional KUD / kelompok tani).
- Period price list (*Harga TBS*): crop, date from–to, price per kg (entered by hand), optional per farmer group.
- Farmer advances (*pinjaman / pupuk kredit*): vendor bill credit lines; *Buat tagihan* per farmer per period = vendor
  bill from the PO with advance deduction lines up to the balance; PPh 22 when the company is a collector (§7).
- *Keluar*: from a sale order (mill / buyer), creates / validates the delivery with estate net; *Netto PKS* and mill
  grading entered on return → invoice quantity = mill net after grading; shrink (estate net − mill net, %) per trip.

### 3f. Immature plantation (TBM)
- Costs posted with the analytic of a TBM block (field work, material, vendor bills, payroll lines with that analytic)
  accumulate on account *Tanaman belum menghasilkan* (company setting) via the block's *Kapitalisasi* button per period
  (journal entry moving period cost from expense to TBM) *(default)*.
- *Jadikan TM*: creates an `athera_asset` (category *Tanaman produktif*, cost = TBM balance of the block, start date =
  date of maturity, useful life per crop *(default sawit 25, karet 25, kopi 15 years commercial)*, fiscal group 4 = 20 years, §7), block
  status → TM.

## 4. Relations and buttons
Block ↔ analytic account (one-to-one), harvest lines, work orders, tickets via sheets, asset. Smart buttons on block
(Panen, Perawatan, Biaya, Aset), afdeling (Blok), worker (Panen, Premi), farmer partner (Tiket, Pinjaman), sale order
and PO (Tiket timbang). Sheet → stock receipt; ticket → PO / receipt or delivery / invoice.

## 5. Views, search and filter
- Block: list, form, kanban by afdeling (status colour), pivot / graph (production, ton/ha). Sheet: list, form with
  lines, calendar by date. Work order: list, form, calendar. Ticket: list, form, pivot (kg per farmer / period).
- Search: block code, afdeling, worker, mandor, farmer, plate; filters *Hari ini*, *Bulan ini*, *TBM*, *TM*, *Masuk*,
  *Keluar*, *Belum ditagih*; group-by afdeling, block, crop, worker, farmer, month.
- Menus: *Perkebunan → Operasional* (Panen, Perawatan, Tiket timbang), *Petani* (Petani, Harga TBS, Pinjaman),
  *Laporan* (Produksi, Produktivitas pemanen, Biaya per kg, Rekap premi, Pembelian plasma, Susut PKS),
  *Konfigurasi* (Pengaturan, Afdeling, Blok, Tanaman, Aturan premi).

## 6. Dashboard
App home: production today / this month (kg, ton/ha), plasma kg bought this month, trips to mill and shrink %, sheets
not yet confirmed, unbilled tickets. `overview_figures()` per company for Insight: production this month, ton/ha
(rolling 12 months), cost per kg this month, plasma purchases this month, shrink %, TBM balance.

## 7. Indonesian / market-ready
Checked 2026-12-22 (sources in `REFERENCES.md`):
- **PPh 22 on purchases of plantation produce** (PMK 81/2024, now PMK 51/2025): 0.25 % of the price excl. PPN, collected
  by an *industry or exporter* buying unprocessed produce for its own industry or export; purchases up to Rp 20 juta
  per tax period (no splitting) exempt. Company setting *Pemungut PPh 22 hasil perkebunan* (off by default: an estate
  that only resells TBS to a mill is not a collector *(default)*); when on, farmer bills get the CE withholding tax
  `PPh 22 0,25 %` once the period total exceeds the threshold, and the ticket list exports the bukti potong data.
- **PPN on agricultural produce** (PMK 64/2022 as amended by PMK 11/2025): a PKP may choose *PPN besaran tertentu*
  1.1 % of the selling price (unchanged by the 12 % rule, PMK 131/2024); otherwise normal PPN. Company setting picks the
  sales tax of the crop product (`PPN 1,1 % besaran tertentu` from data, or the normal PPN); non-PKP: none. The exact
  lampiran wording for TBS is re-checked at build.
- **Accounting**: bearer plants per PSAK 216 (ex PSAK 16): TBM accumulates cost like construction in progress,
  depreciated from maturity (TM); harvested crop is inventory at cost in Odoo *(default; PSAK 241 fair value of
  produce on the plant is not booked — UMKM clients report under SAK EMKM / SAK EP at cost)*.
- **Fiscal depreciation** (PMK 72/2023 art. 13–15): tanaman keras (sawit, karet, kopi) = Kelompok 4, 20 years,
  straight line, from the month of commercial production; raising and maintenance costs are capitalised. `athera_asset`
  fiscal group `g4` on *Jadikan TM*; which TBM costs are excluded fiscally (labour) is re-checked at build.
- **TBS price** (Permentan 13/2024, replaces Permentan 01/2018): provincial team under Disbun sets the price periodically;
  entered by hand in *Harga TBS* (build default 5).
- PPh Final 0.5 % UMKM (PP 55/2022 as amended by PP 20/2026) via `athera_l10n_id_pph_final`, as other verticals.
Amounts IDR without decimals, weights kg with no decimals, area ha with 2 decimals, dates `dd/mm/yyyy` Asia/Jakarta.
English source strings + `i18n/id.po`; manifest complete, `static/description/` (icon, `index.html`), `GUIDE.md`; no
hard-coded company values; clean uninstall.

## 8. Out of scope (build default 7)
GIS / maps, drone, mobile offline harvest app, mill processing (CPO, kernel), RSPO / ISPO traceability, weighbridge
hardware integration (weights typed in), Disbun price API, nursery (pembibitan) stock per seedling, rainfall records,
replanting chips.

## Checks (`make test`)
Block creates and archives its analytic; one harvest sheet per mandor per day; TM blocks only on harvest lines; kg from
janjang × bunch weight; confirm posts one receipt with per-block analytic, cancel reverses; piece-rate below / at /
above basis and penalties; payroll input rerun replaces, refused on a confirmed slip (glue); work order issues material
with block analytic; weighbridge net, sortasi, period price, PO / receipt per farmer per period; bill with advance
deduction capped at the balance; PPh 22 line only when the company is a collector; delivery ticket invoices mill net and
reports shrink; TBM capitalisation per period once, *Jadikan TM* creates the asset with the TBM balance; access (mandor
sees no prices, only own sheets); company isolation; view helper (all views and menus load as Mandor / Krani /
Manager), overview figures; clean uninstall; `id_ID`.

## Build notes (P.2, 2026-12-22)
Where the build differs from the text above, and why:
- **Piece-rate to payroll** has no *Kirim ke Payroll* button: like `athera_payroll_attendance`, the glue adds the inputs
  *Piece-rate Daily Wage* (`PLT_WAGE`) and *Harvest / Field Work Premium* (`PLT_PREMIUM`, premium − penalties) every time
  a payslip is computed, from the pay in the payslip period; a rerun replaces them. The components are linked to the
  slip's salary structure when a worker has pay; their debit account is set once by the user. Cancelling a harvest
  sheet is refused when the pay is on a confirmed payslip.
- **Basis** is per piece-rate rule only (no per-block override): one worker may harvest several blocks a day, and the
  basis applies to the worker-day.
- **Harvest receipts** carry the block on each stock move (one move per block, moves not merged) but no analytic
  distribution: the block analytic holds costs only, so *cost per block* and *TBM* read it without revenue mixed in.
- **Analytic lines** of plan *Plantation Blocks* are stored in the plan column (`x_plan<id>_id`), not `account_id`;
  block queries use `plan._column_name()`.
- **Material issue** goes to a per-company virtual location *Plantation Field Use* (valuation account = the material
  expense account when set), so CE stock valuation creates the analytic cost line of the block.
- **Farmer advance account** must be a current asset, not a receivable: Odoo refuses receivable accounts on vendor bills.
- **PPh 22** is a negative bill line on the PPh 22 payable account (not a CE tax): the threshold is per farmer per
  month over all crop bills, which a line tax cannot see.
- **Mill delivery**: the sale order line's delivered quantity = sum of the mill net after grading of its confirmed
  tickets (0 until the mill weight is entered); the stock move keeps the estate net, the difference is the shrink.
- **TBM**: *Kapitalisasi* posts Dr TBM / Cr capitalised-cost (contra-expense) for the block's analytic cost since the
  last capitalisation; *Jadikan TM* posts Dr asset account of the bearer-plant category / Cr TBM and confirms an
  `athera_asset` (commercial life from the crop, fiscal group `g4`). Plantation managers also get *Assets / User*.
- **Trucks** are a free-text plate and driver on the ticket (no `fleet` dependency).
- **Dates** (P.3): the stock moves and the analytic cost lines of a harvest sheet or work order take the document
  date (not the validation date), so TBM capitalisation and cost per period follow the field date.
- **Piece-rate amounts** are rounded to the company currency; the payslip rounds its lines to whole rupiah.
