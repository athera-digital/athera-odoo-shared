# Athera Consolidation — user guide

Menu *Akuntansi → Laporan → Konsolidasi* (or *Invoicing → Laporan → Konsolidasi* without the Athera Accounting app).
Who: *Konsolidasi / Pengguna* opens the reports (implies accounting read access); *Konsolidasi / Manager* also sets up
groups and makes adjustments. A group is visible only to users allowed in **every** member company.

1. **Before you start**: each subsidiary is its own company (not a branch) in the same database, uses the same currency
   (IDR) and the same chart of accounts codes (`l10n_id`) as the parent. Inter-company invoices, bills and entries carry
   the other company's partner (the partner Odoo creates for each company).
2. **Group** (*Konsolidasi → Grup*, Manager): name, *Perusahaan Induk* (added as a member automatically), then one line
   per subsidiary with its *Akun Investasi (Induk)*: the parent's account holding that investment. When several
   subsidiaries share one investment account, give the investment entries the subsidiary as partner.
3. **Reports** (*Konsolidasi → Laporan*): pick the group, *Neraca Saldo Konsolidasi*, *Laba Rugi*, *Neraca* or
   *Rekonsiliasi Antar Perusahaan*, the dates, then *Tampilkan*, *PDF* or *XLSX*. Columns: each member (with its
   branches), *Eliminasi*, *Penyesuaian*, *Konsolidasi*. Only posted entries count; nothing is posted anywhere.
4. **What is eliminated automatically**
   - The parent's investment balance against the subsidiary's paid-in capital (accounts of type *Ekuitas*). A difference
     shows as *Selisih eliminasi investasi* with a warning: book goodwill or the cause as an adjustment.
   - Items whose partner is another member company on receivable, payable, income and expense accounts, and on any
     account tagged *Antar perusahaan* (e.g. inter-company loans: tag the account in its form, tab *Tags*).
   - When both sides do not match, the rest stays on *Selisih antar perusahaan (laba rugi / neraca)* and a warning is
     shown. Open *Rekonsiliasi Antar Perusahaan*: per pair of companies, A + B should be 0; the difference is what one
     company has not booked (find the missing bill or invoice and post it in that company).
5. **Adjustments** (*Konsolidasi → Penyesuaian*, Manager): for what elimination does not cover, e.g. unrealised profit
   on inter-company stock still unsold (Dr *HPP* / Cr *Persediaan*), goodwill, dividends from a subsidiary. Lines use
   the parent's accounts, must balance, and count once *Dikonfirmasi*. The profit and loss uses adjustments dated in the
   period; the balance sheet and trial balance those dated from the start of the fiscal year. Adjustments do not carry
   forward: *Salin ke Bulan Berikut* copies one as a draft for the next month. Reset to draft before editing.
6. **Overview** (*Konsolidasi → Ikhtisar*): per group this fiscal year's revenue and net profit, total assets today,
   the sum of inter-company differences and draft adjustments. Insight reads the same figures (`overview_figures`).
7. **API** (JSON-2, an API key of a user with *Konsolidasi / Pengguna*): `athera.consolidation.report` methods
   `trial_balance(group_id, date_from, date_to)`, `profit_loss(group_id, date_from, date_to)`,
   `balance_sheet(group_id, date_to)`, `intercompany(group_id, date_from, date_to)`.

Not covered: partial ownership / non-controlling interest, other currencies, associates, goodwill calculation,
automatic mirror invoices, consolidated cash flow, different charts per member.
