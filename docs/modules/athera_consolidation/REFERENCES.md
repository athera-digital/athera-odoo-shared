# athera_consolidation — references (T4: feature reference only; Enterprise code never read)

| Checked | Reference | Feature taken |
|---|---|---|
| 2026-12-22 | Odoo 20 CE multi-company, `athera_gl_tb` trial balance, `athera_l10n_id_reports` layouts on image `20.0-0.20.0` | Member balances and statement layout reused as is |
| 2026-12-22 | PSAK 110 *Laporan Keuangan Konsolidasian* (ex PSAK 65, adoption of IFRS 10; IAI renumbering 01-01-2024). pwc.com/id/en/publications/assurance/psak-pocket-guide-2026.pdf ; web.iaiglobal.or.id Buletin Implementasi 7 | Control-based consolidation; combine like items; eliminate investment vs equity; full elimination of intra-group balances, income, expense, unrealised profit |
| 2026-12-22 | Intra-group elimination in practice (worksheet only, not posted to member ledgers). jurnal.id/id/blog/eliminasi-transaksi-antar-entitas ; jurnal.id/id/blog/jurnal-eliminasi-konsolidasi | Worksheet columns, no consolidation journal (§3) |
| 2026-12-22 | SAK EP (from 01-01-2025, replaces SAK ETAP) Bab 9 *Laporan Keuangan Konsolidasian dan Laporan Keuangan Tersendiri*. web.iaiglobal.or.id Materi Presentasi Sosialisasi SAK Entitas Privat ; jurnal.id/id/blog/sak-ep | Same procedure for private entities (§7) |
| 2026-12-22 | Odoo public documentation, *Accounting → Consolidation* (Enterprise, feature list only) | Idea of a group of companies and an elimination column; **all models, names and rules are Athera's own** |
