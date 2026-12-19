# Athera Accounting — user guide

**App:** *Akuntansi* (Accounting). **Groups:** Settings → Users → *Accounting App*: *User* (entries, journal items,
closing lists, reports) or *Manager* (also configuration, lock dates, year-end allocation).
*Faktur* (Invoicing) keeps customer invoices, vendor bills, credit notes, products, partners and *Analisis Faktur*.

## Ikhtisar (Overview)
One card per company: draft entries, entries to review, anomalies, result of the current year (click: monthly P&L graph),
last year's result not yet allocated, and the five lock dates. Managers have the *Alokasikan* and *Kunci Periode* buttons.

## Transaksi, Tinjauan, Laporan
The Odoo menus for journal entries and items, review and reporting now live here. Extra filters: *Perlu Ditinjau*,
*Anomali*, *Alokasi Akhir Tahun* (entries); *Laba Rugi*, *Neraca* and group-by *Tipe Akun* (journal items).
Every list also opens as pivot and graph.

## Penutupan (Closing)
1. **Kunci Periode**: global, tax, sales and purchase lock dates, plus the hard lock (permanent: tick the confirmation).
   Odoo refuses a lock while draft entries or unreconciled bank lines remain in the period, and logs every change in the
   company's chatter. Entries dated in a locked period are posted on the first open date.
2. **Alokasi Akhir Tahun**: pick the fiscal year (default: last year), check *Laba/Rugi Tahun Ini* and *Akan Dialokasikan*,
   add destination accounts (default: *Akun Laba Ditahan* from Settings → Fiscal Periods) whose amounts add up, then
   *Buat Jurnal*. Review the draft entry and post it. One allocation per fiscal year (cancel it to redo).
3. **Jurnal Alokasi**, **Pengecualian Kunci**, **Amankan Jurnal**: lists and Odoo's secure-entries wizard.

## Uninstall
Uninstalling returns every menu to *Faktur*; journal entries already posted are not touched.
