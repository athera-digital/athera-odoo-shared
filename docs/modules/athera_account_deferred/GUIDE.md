# Athera Deferred Revenue and Expense — user guide

Part of the *Akuntansi* app. Groups: *Aplikasi Akuntansi / Pengguna* (see deferrals, recognise due months) and *Manajer*
(settings). A billing user only fills two dates on an invoice line.

1. **Settings** (*Akuntansi → Konfigurasi → Pengaturan → Penangguhan*, Manager): deferred revenue account, deferred expense
   account, journal and method. With the Indonesian chart they are filled on install: *28110030 Pendapatan Diterima Dimuka*,
   *11210040 Biaya Dibayar Dimuka* and the miscellaneous journal. Method *Per bulan* (equal share per month, the start month
   counts in full) or *Per hari* (share by the days of the period in each month).
2. **On the invoice or bill**: show the optional columns *Tanggal Mulai* and *Tanggal Akhir* in the lines (column picker at the
   right of the lines header) and fill them, e.g. a yearly subscription 01/01/2026–31/12/2026 or rent paid for two years.
   The account stays the normal income or expense account. Tax (PPN) is not deferred: it follows the invoice as usual.
3. **Post**: the invoice is posted as normal and a second entry moves the line amount (without tax) to the deferred account on
   the invoice date. Smart button *Penangguhan* on the invoice opens it; the deferral shows the monthly schedule. A period that
   lies entirely in the invoice's month is not deferred.
4. **Recognition** posts itself every day for months that have ended (scheduled action), each month one entry
   (*Dr Pendapatan Diterima Dimuka / Cr pendapatan* or *Dr biaya / Cr Biaya Dibayar Dimuka*) with the line's analytic
   distribution. *Akui s.d. Hari Ini* on the deferral does it at once. After the last month the deferral is *Selesai*.
5. **Correcting**: reset the invoice to draft before any month is recognised: the deferral entry is reversed and the deferral is
   *Dibatalkan*; posting again creates a new one. After a recognition, make a credit note instead (with the same dates, it is
   deferred with a negative amount).
6. **Follow-up**: *Akuntansi → Penangguhan → Pendapatan Diterima Dimuka / Biaya Dibayar Dimuka* (list, kanban, pivot, graph of
   what is still to recognise) and *Jadwal Pengakuan* (every month, recognised or not). The *Ikhtisar Akuntansi* card shows
   revenue and expenses still to recognise and the months due.
