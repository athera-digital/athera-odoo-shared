# Athera Budget — user guide

App *Anggaran*. Groups: *Aplikasi Anggaran / Pengguna* (prepare draft budgets, read actuals) and *Manajer* (approve, revise, close).

1. **New budget** (*Anggaran → Anggaran → Baru*): name, period (default the current fiscal year), responsible person.
2. **Lines**: per GL account (e.g. Beban Gaji), per analytic account (e.g. a project or department), or both (account within a
   project). Each line has its own period, usually one month. *Isi Baris Bulanan* splits a yearly total over the months of
   the budget (the last month takes the rounding rest). Revenue accounts make revenue lines automatically.
3. **Approve**: *Setujui* (Manager). Lines are then locked; actuals are tracked from posted journal items (account lines) or
   analytic lines (analytic lines, incl. timesheet costs).
4. **Actual vs plan**: *Anggaran → Analisis* (pivot: account/analytic × month, measures planned, actual, theoretical,
   variance; graph planned vs actual). Filter *Melebihi Anggaran* lists overspent lines. *Realisasi* on a line opens the items.
   Actuals refresh daily, when a menu is opened, and with *Perbarui Realisasi*.
5. **Change an approved budget**: *Revisi* makes a new draft "… Rev 1" (original becomes *Direvisi*); edit and approve it.
6. **Year end**: *Selesai* closes the budget; it stays in reports.
