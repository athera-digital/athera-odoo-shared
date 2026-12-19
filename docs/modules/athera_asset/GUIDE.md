# Athera Assets — user guide

App *Aset*. Groups: *Aplikasi Aset / Pengguna* (register and run assets) and *Manajer* (categories, back to draft).

1. **Categories first** (*Konfigurasi → Kategori Aset*, Manager): click *Buat Kategori Fiskal Indonesia* to get Kelompok 1–4,
   Bangunan Permanen and Bangunan Tidak Permanen with their PMK 72/2023 useful lives. Fill each category's accounts (asset,
   accumulated depreciation, depreciation expense, disposal gain/loss) and the journal. Set *Buat dari Tagihan* to *Draft Aset*
   or *Aset Terkonfirmasi* when bills should create assets. Assets not in the PMK annex use Kelompok 3.
2. **From a vendor bill**: book the purchase on the category's asset account; posting the bill creates one asset per line
   (smart button *Aset* on the bill). Draft assets wait in *Ikhtisar → draft aset dari tagihan vendor*; open, check, *Konfirmasi*.
3. **By hand** (*Aset → Aset → Baru*): name, category, acquisition date, cost, salvage value. The commercial method and life
   come from the category and can be changed while draft. The fiscal side (group, method, life) is separate: e.g. commercial
   4 years but fiscal Kelompok 2; a permanent building may use a fiscal life above 20 years (with the DJP notice).
4. **Assets from earlier books**: tab *Saldo Awal* — *Penyusutan Awal s.d.* (e.g. 31/12/2025) and the commercial and fiscal
   accumulated depreciation up to that date. The board starts the next month. Post the opening balances with a journal entry.
5. **Depreciation** posts itself every day for months that have ended (scheduled action); *Posting Penyusutan s.d. Hari Ini* on
   the asset or the overview does it at once. Entries: depreciation expense / accumulated depreciation, in the category journal.
   The depreciation start month counts in full; after the last month the asset is *Habis Disusutkan*.
6. **Change value**: *Ubah Nilai* — capitalised addition (also fiscal), revaluation increase or impairment (commercial only),
   or a new remaining useful life. Depreciation before that month is posted; the rest is recalculated.
7. **Dispose or sell**: *Lepas / Jual* — date, sale or scrap, price and customer. Depreciation stops in the month before; the
   disposal entry moves the book value to the gain/loss account and, for a sale, a draft customer invoice is made (add PPN there
   if the sale is taxable). Gain or loss = balance of that account.
8. **Reports**: *Laporan → Penyusutan Fiskal* per tax year (group, method, opening value, fiscal and commercial depreciation,
   *Koreksi Fiskal* = commercial − fiscal, disposal values) with pivot/graph and export for the SPT attachment;
   *Aset → Jadwal Penyusutan* (all months, posted or not) with pivot/graph.
