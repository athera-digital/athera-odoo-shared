# Athera Barcode — user guide

App *Barcode*. Who: *Inventory / User* scans, validates and counts; *Inventory / Administrator* also applies counts,
edits scan rules and sees the report. Scanners: any USB/Bluetooth scanner in keyboard mode that ends a scan with Enter
or Tab, a handheld terminal with a browser, or the phone camera (camera button, top right).

1. **Barcodes on records**: products (*Barcode* field), packagings (product → *Units & Packagings*, barcode per
   packaging), locations (*Inventory → Configuration → Locations*, field *Barcode*), operation types (field *Barcode*),
   lots/serials and packages by their name. Labels: CE product, location, lot and package label reports.
2. **Nomenclature** (*Barcode → Configuration → Nomenclatures*, company setting in Inventory): *Default* or *GS1*. With
   GS1 a GS1-128 code such as `(01) GTIN (30) quantity (10) lot` fills product, quantity and lot in one scan.
3. **Command sheet** (*Barcode → Configuration → Command Sheet*, or Inventory settings): print it and keep it at the
   packing table. Codes: `ATH.VALIDATE`, `ATH.CANCEL`, `ATH.MAIN`, `ATH.PACK`, `ATH.SCRAP`, `ATH.PRINT`, `ATH.FILL`.
4. **Scan rules** (operation type → tab *Barcode*):

   | Rule | Effect |
   |---|---|
   | Scan source location: *Mandatory* | products are refused until a source location is scanned |
   | Scan destination location: *Mandatory* | validation is refused until every scanned line got a destination scan |
   | Only products in the document | other products are refused |
   | Every line must be scanned | validation is refused until every line is fully scanned; *Take all* is hidden |
   | Lot/Serial must be scanned | tracked products count only after their lot/serial (receipts always ask for it) |

   Defaults: receipts — destination optional; deliveries — source optional; internal — both optional.
5. **Receiving / delivering**: open the transfer (scan its reference, or pick the operation type then the transfer),
   scan products (a packaging barcode adds its quantity), then the lot/serial when asked. Internal transfers and putaway:
   scan the products, then the destination location. Scan a package to move it whole; scan an empty package or
   `ATH.PACK` to pack the scanned lines. *Validate* writes the scanned quantities; not scanned lines go to a backorder
   (CE wizard) or are dropped as the operation type says. The transfer is marked *Validated by scan* with user and date.
6. **Batch transfers** are created in Inventory; in Barcode open *Batch transfers*, scan as above; each transfer has a
   colour; scans fill the earliest scheduled transfer first; *Validate* validates the batch.
7. **Stock count**: *Stock count* (or *Count with Barcode* on *Inventory → Physical Inventory*). Scan a location (only
   with several locations), then the products and lots; *Count entire location* lists every product there. Counts are
   saved on the quants (*Counted*, *Assigned To*). Administrators see the system quantity and press *Apply*; with
   *Users May Apply Counts* (Inventory settings) users may apply too.
8. **Report**: *Barcode → Reporting → Scanned Transfers* (graph/pivot by date, user, operation type).
