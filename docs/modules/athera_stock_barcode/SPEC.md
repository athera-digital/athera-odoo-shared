# athera_stock_barcode — SPEC

Phase 5 step B3 (`docs/PHASE5.md`, track B). Own app **Barcode**: a mobile-first scanning screen for receipts, deliveries,
internal transfers, batch transfers and stock counts, driven by a hardware scanner (keyboard wedge) or the phone camera.
Enterprise has this in `stock_barcode`; CE 20 has the barcode fields, the nomenclatures, the scanner services and the label
reports, but no scanning screen. Defaults marked *(default)* accepted by the owner 2026-12-20 ("ok default").

## 1. Existing Odoo first (CE 20, image `20.0-0.15.0`)
| CE already has | Used as |
|---|---|
| `barcode` on `product.product` / `product.template`, `stock.location`, `stock.picking.type`, `stock.package.type`; `product.uom.barcode` (packaging barcodes); `stock.lot.name`, `stock.package.name` | Everything that can be scanned; no new barcode field |
| `barcodes` (`barcode.nomenclature`, `barcode.rule`, `barcode_handlers` service for keyboard-wedge scanners, `error.mp3`) + `barcodes_gs1_nomenclature` (GS1 AIs: GTIN, lot (10), serial (21), quantity (30/31xx), expiry (17)) | Parsing of every scan with the company nomenclature (Default or GS1); error sound |
| `web` `BarcodeVideoScanner` / `BarcodeDialog` (ZXing in the browser, camera) | Camera scanning on phones and tablets |
| `stock.picking` (`action_assign`, `button_validate` + backorder / immediate wizards, `action_put_in_pack`), `stock.move.line` (`quantity`, `picked`, `lot_id` / `lot_name`, `package_id`, `result_package_id`, `location_id` / `location_dest_id`, `owner_id`) | Scan screen writes move lines and calls the CE buttons; no parallel picking model |
| `stock.picking.batch` (in `stock` since CE 20) | Batch screen: lines of all its pickings grouped by location |
| `stock.quant` inventory mode (`inventory_quantity`, `inventory_quantity_set`, `user_id`, `inventory_date`, `action_apply_inventory`), *Physical Inventory* | Count screen sets counted quantities on quants; applying stays CE |
| `stock.scrap` | *Scrap* command on a scanned product |
| Reports `report_location_barcode`, `report_lot_barcode`, `report_package_barcode`, product labels (`product.label.layout`) | Labels; Athera adds only the command sheet and the operation-type sheet |

New models and reason: none for stock data. One `res.config.settings` block and fields on `stock.picking.type` (scan
rules) and `stock.picking` (*validated by scan*, user, date) *(default)*. The screen is an OWL client action
`athera_stock_barcode.main` that calls server methods on the CE models (`athera_barcode_*`), so the logic is tested in Python.
CE setting *Barcode Scanner* (`module_stock_barcode`) would try to install the Enterprise module: hidden while this module
is installed, replaced by its own settings block *(default)*.

## 2. Users and access
No new group *(default)*: *Inventory / User* scans and validates operations and counts; *Inventory / Administrator* applies
counts and edits scan rules. Option *Users may apply counts* (company setting, default off). Record rules = CE (company,
operation type). Portal: none.

## 3. Features
### 3a. Main menu (app home)
Big buttons: *Operasi* (operation types with ready / waiting / late counts → list of their open pickings), *Batch*, *Hitung
Stok* (counts assigned to me, or all for managers), *Pindai dokumen* (scan a picking reference, batch name or operation-type
barcode to open it), *Cetak lembar perintah*. Keyboard-wedge and camera button on every screen; sound + red banner on errors,
green on success.

### 3b. Operation screen (one picking)
- Header: reference, partner, source → destination, scheduled date, status; lines grouped by location, each line
  *picked / demand* with UoM, lot, package, colour (grey open, green done, yellow partial, red over).
- Scan **product** → +1 on the matching reserved line, else on a new line (unless restricted); **packaging** barcode →
  + packaging quantity; GS1 → product + lot / serial + quantity (+ expiry date on new lots with `product_expiry`).
- Scan **lot / serial** → sets the lot on the current line (receipts: `lot_name` creates the lot; serial scanned twice
  refused); tracked products wait for a lot scan before counting on receipts (operations that create lots) and wherever
  *Wajib pindai lot/serial* is on; deliveries count on the reserved lot otherwise.
- Scan **location** → source (outgoing / internal) or destination (incoming / internal), checked against the operation's
  locations (child locations only).
- Scan **package** → whole package moved (source package) or as destination package (`result_package_id`); *Masukkan ke
  paket* (CE `action_put_in_pack`).
- Edit line: quantity (+1 / −1 / keypad), lot, destination, package; *Tambah produk* without barcode; *Ambil semua* (fill
  demand) per line *(default: allowed unless full scan is required)*.
- *Validasi* → CE `button_validate`; backorder / immediate-transfer wizards shown in the screen; afterwards the picking is
  flagged *validated by scan* with user and date. *Batalkan*, *Buang (scrap)*, *Cetak* (picking, delivery slip, labels).

### 3c. Scan rules per operation type (`stock.picking.type`, tab *Barcode*)
Source location scan *Tidak / Opsional / Wajib*, destination location scan *Tidak / Opsional / Wajib*, *Hanya produk di dokumen*
(refuse products not in the picking), *Wajib pindai semua* (validate only when every line is picked by scan), *Wajib pindai
lot/serial* (tracked products), *Tampilkan lot yang dicadangkan*. Defaults: receipts dest optional, deliveries source optional,
internal both optional, others off.

### 3d. Batch screen
CE batch: lines of all its pickings grouped by location, each picking a colour, done pickings turn green; scanning a product
fills the line of the picking with the earliest scheduled date first *(default)*; *Validasi* validates the batch (CE
`action_done`). Creating batches stays in Inventory.

### 3e. Count screen (`stock.quant`)
Scan location (skipped when the company has one location) → products / lots / packages → counted quantity (+1, keypad);
*Hitung seluruh lokasi* adds every quant of the scanned location; *Tampilkan jumlah sistem* follows CE quant settings
(hidden for users by default). *Kirim* sets `inventory_quantity` / `inventory_quantity_set` and the counting user; managers
(or users when *Users may apply counts* is on) can *Terapkan* (CE `action_apply_inventory`).

### 3f. Command barcodes and labels
Own command codes *(default)* with prefix `ATH.` (`ATH.VALIDATE`, `ATH.CANCEL`, `ATH.MAIN`, `ATH.PACK`, `ATH.SCRAP`,
`ATH.PRINT`, `ATH.FILL`), as Code 128 on a printable command sheet (A4); operation-type barcode sheet (one barcode per
operation type of a warehouse). Product / location / lot / package labels = CE reports, linked from the app.

## 4. Relations and buttons
Picking form, batch form, *Physical Inventory* list: header button *Buka di Barcode* (opens the screen on that record).
Operation type → its open pickings (count per state) in the main menu. Picking → batch (CE). `depends`: `stock`, `barcodes`,
`barcodes_gs1_nomenclature` *(default: GS1 always available; Default nomenclature stays the company default)*. Glues later:
`athera_stock_barcode_mrp` (manufacturing orders) and `product_expiry` handled inside (soft check, no dependency).

## 5. Views, search and filter
- Client action screens (mobile first, 360 px wide up; large touch targets; works in the Odoo mobile browser).
- `stock.picking`: filter *Divalidasi lewat pindai*, group-by *Dipindai oleh*; list optional columns *Dipindai oleh /
  Tanggal pindai*; pivot / graph of pickings by operation type and scan user (CE pivot/graph actions extended).
- `stock.picking.type` form: tab *Barcode* (scan rules, barcode, print sheet).
- Settings: block *Barcode* (nomenclature, *Users may apply counts*, print command sheet).
- Menus: *Barcode → Pindai* (app home), *Laporan* (Operasi dipindai: pivot/graph), *Konfigurasi* (Jenis operasi, Nomenklatur,
  Lembar perintah).

## 6. Dashboard
App home = 3a (operation-type cards with counts). `overview_figures()` per company for Insight: pickings validated by scan
today / this month, share of pickings validated by scan, open counts assigned, count lines with difference ≠ 0.

## 7. Indonesian / market-ready
English source strings + `i18n/id.po` (JS strings too); no client values; manifest complete, `static/description/` (icon,
`index.html`, screenshots), `GUIDE.md`; clean uninstall (fields on CE tables dropped, CE setting visible again).

## 8. Out of scope
Manufacturing / work-order screens (later glue), quality checks, RFID, offline mode, cluster picking / packing station,
product database lookup (`barcodelookup`), direct ZPL printing to label printers, creating batches from the scanner,
transfers created from scratch in the scanner *(default: only existing pickings; internal transfer from scratch = later)*.

## Checks (`make test`)
Python (server methods): product scan +1 on the reserved line; unknown barcode → error; *Hanya produk di dokumen* refuses
others; packaging barcode adds its quantity; GS1 string → product + lot + quantity (+ expiry); receipt lot by name creates
the lot; serial scanned twice refused; tracked product waits for lot when required; location scan sets source / destination,
refuses a location outside the operation; mandatory location scan blocks validate; *Wajib pindai semua* blocks validate until
all lines are picked; package scan moves the package; put in pack; validate with backorder wizard → backorder created;
*validated by scan* + user + date set; batch scan fills the earliest picking first, batch validate; count: location → product
sets `inventory_quantity`, *Hitung seluruh lokasi*, user cannot apply unless the setting is on, manager applies → quant
quantity updated; command barcodes; company isolation (other company's location / product refused). JS: the image has no
Chrome, so an HttpCase tour would be skipped; the screen is checked with Playwright on a local instance instead (main menu,
keyboard-wedge + typed scans, unknown barcode, lot prompt, validate → backorder wizard → done, count + apply, 0 console
errors). View helper (list/form/pivot/graph/search load,
menus open as Inventory User), overview figures. Clean uninstall.
