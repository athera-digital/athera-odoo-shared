# Athera Plantation — user guide

App **Perkebunan**. Groups: *Mandor* (own harvest sheets and field work, no prices or pay), *Krani timbang* (weighbridge
tickets), *Manager* (everything, incl. confirming harvest sheets, farmer bills, advances, TBM → TM, reports). With
*Penggajian* (`athera_payroll`) the glue *Athera Plantation - Payroll* installs by itself.

1. **Settings** (*Perkebunan → Konfigurasi → Pengaturan*): estate name, labour rate per HK (cost estimate), material
   expense account, TBM account + contra account *Biaya dikapitalisasi*, farmer advance account (current asset, not
   receivable), PPh 22 only if the company is an industry / exporter collecting it (PMK 51/2025; rate 0.25 %, threshold
   Rp 20 juta per farmer per month, payable account).
2. **Crops** come with products *TBS*, *Lateks Karet*, *Kopi Gelondong* (kg, invoiced on delivered quantity); set the
   cost price of the crop product (harvest is valued at it) and, for a PKP, its sales tax (normal PPN or *PPN besaran
   tertentu* 1.1 %).
3. **Afdeling and blocks**: code, crop, area, planting year, trees, BJR (sawit), status TBM / TM. Each block gets its own
   analytic account in plan *Blok Kebun*; every cost carrying it is the cost of the block.
4. **Piece-rate rules** per crop and work type: basis per day, daily wage (pro rata below basis; 0 if the contract
   pays it), rate above basis, rate above 2× basis, penalties for buah mentah / tangkai panjang.
5. **Harvest** (*Operasional → Panen*): one sheet per mandor per day; per line worker, block (TM only), janjang (kg =
   janjang × BJR, or type the kg), brondolan, penalties. A manager confirms: the crop goes into stock (one move per
   block) and the piece-rate pay per worker is computed. *Batalkan* takes the crop out again and removes the pay
   (refused once the pay is on a confirmed payslip).
6. **Field work** (*Operasional → Perawatan*): block, type, workers × HK (and output for piece-rate types), materials by
   total, per tree or per ha. *Selesai* issues the materials from stock to the block (cost on its analytic account).
7. **Crop prices** (*Petani → Harga TBS*): price per kg per period (e.g. the Disbun price), optionally per farmer group.
8. **Weighbridge in** (*Tiket Timbang*, *Masuk*): farmer, plate, gross, tare, sortasi %. *Konfirmasi* adds a line to the
   farmer's purchase order of that price period (created if missing) and receives the net after sortasi.
9. **Advances** (*Petani → Pinjaman*): loan or fertiliser on credit, posted from a cash / bank or general journal.
10. **Farmer bill**: button *Tagihan Petani* on the purchase order (or *Tagih Semua Petani* on the price period): vendor
    bill of the received crop, minus open advances (up to the bill amount) and PPh 22 when it applies.
11. **Weighbridge out** (*Keluar*): sale order of the mill / buyer (crop product, contract quantity, price). *Konfirmasi*
    delivers the estate net; enter *Netto PKS* and *Grading* from the mill's ticket: the order's delivered quantity =
    mill net after grading, so the invoice follows the mill; shrink per trip in *Laporan → Susut PKS*.
12. **TBM**: on an immature block, *Kapitalisasi Biaya TBM* moves its cost since the last capitalisation to the TBM
    account (once per period). *Jadikan TM*: capitalises up to the date, moves the TBM balance to the bearer-plant asset
    category (mark *Tanaman Produktif*; fiscal Kelompok 4, 20 years) and starts depreciation; the block becomes TM.
13. **Payroll** (with the glue): computing a payslip adds inputs *Upah Harian Borongan* and *Premi Panen / Perawatan*
    from the pay in the payslip period (rerun replaces); both components are added to the salary structure when needed;
    set their debit account once.
14. **Reports**: *Produksi* (kg per block / month, kg per ha), *Produktivitas Pemanen*, *Rekap Premi*, *Pembelian Petani*,
    *Susut PKS*; block form shows cost per kg and ton per ha; *Ikhtisar* per company.
