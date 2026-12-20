# athera_payroll + athera_l10n_id_payroll — references

T4: Odoo Enterprise `hr_payroll` / `l10n_id_hr_payroll` code never read; feature reference = public Odoo 20.0 *Payroll*
docs only. Rules below were checked 2026-12-20 for the rules **in force on that date**. Each figure becomes a dated
`athera.payroll.rate` record; re-check every January (PTKP, DTP), every March (JP cap) and on any new regulation.

## Law
| Rule | In force 2026-12-20 | Source |
|---|---|---|
| Labour law | UU 27/2026 *Pelindungan Ketenagakerjaan* (in force 28-10-2026, revokes UU 13/2003); Pasal 310 keeps PP 35/2021 and Permenaker 6/2016 where not in conflict; new PPs due by 28-10-2027 — re-check overtime / THR / severance then | https://parikesit.law/id/insights/uu-27-2026-labour-protection-law-employer-obligations-9ed3cf (secondary; official text not reachable) |
| PPh 21 method | PP 58/2023 + PMK 168/2023, not amended (PP 20/2026 amends PP 55/2022 only) | https://perpajakan.ddtc.co.id/id/sumber-hukum/peraturan-pusat/peraturan-pemerintah-58-tahun-2023 · https://perpajakan.ddtc.co.id/id/sumber-hukum/peraturan-pusat/peraturan-menteri-keuangan-168-tahun-2023 |
| TER categories | A = TK/0, TK/1, K/0 · B = TK/2, TK/3, K/1, K/2 · C = K/3 (PP 58 Pasal 2(4)); PTKP status as at the start of the year | PP 58/2023 |
| TER tables | Monthly A (44 rows), B (40), C (41), daily (≤ 450,000 → 0 %, 450,001–2,500,000 → 0.5 %) — full tables in `athera_l10n_id_payroll/data/rate_data.xml`; every bound machine-checked against an OCR of the official scanned PP 58 Lampiran (jdih PDF pp. 11–25) and the Ortax extraction (all match), rates from the OCR plus an image spot check (2026-12-20) | https://betta.ortax.org/storage/splash/2024/02/Tabel-Tarif-dan-TER-PPh-Pasal-21-Tahun-2024-1.pdf · https://jdih.kemenkeu.go.id/download/e47c3fc4-a912-4bf1-bcad-335fee3f71f8/2023pp058.pdf |
| Last period | Pasal 17 on annual PKP − PPh 21 withheld Jan–(n−1); December or the month employment ends | PMK 168/2023 |
| Pasal 17 (UU HPP) | ≤ 60 jt 5 % · ≤ 250 jt 15 % · ≤ 500 jt 25 % · ≤ 5 M 30 % · > 5 M 35 % | UU 7/2021 |
| Biaya jabatan | 5 % of gross, max 6,000,000 / year (500,000 / month) | PMK 168 Pasal 10(2) |
| PTKP | 54,000,000 self; +4,500,000 married; +4,500,000 per dependant (max 3) → TK/0 54.0 jt, K/0 58.5, K/1 63.0, K/2 67.5, K/3 72.0 jt; unchanged for 2026 | PMK 101/2016 · https://nasional.kontan.co.id/news/kemenkeu-tak-ada-kenaikan-batas-penghasilan-tidak-kena-pajak-pada-2026 |
| Non-NPWP surcharge | 20 % higher not applied when the NIK is valid in DJP (NIK = NPWP); Coretax refuses a bupot without valid NIK/NPWP → module requires a 16-digit NIK, optional flag *NIK belum valid* applies 120 % | UU PPh Pasal 21(5a) · https://news.ddtc.co.id/berita/nasional/1800569/nik-sudah-masuk-sistem-djp-tarif-pph-lebih-tinggi-tidak-dikenakan (medium confidence) |
| Income / deductions | In gross: employer JKK, JKM (Pasal 5(3)d), employer BPJS Kesehatan (5(3)e). Not income: employer JHT, JP (Pasal 7c). Annual deductions: biaya jabatan, employee JHT + JP, zakat paid through the employer (Pasal 10(1)); employee 1 % Kesehatan not deductible. THR / bonus = irregular income added to the month paid (5(3)b) | PMK 168/2023 |
| Non-permanent | Paid monthly → TER monthly; not monthly and daily ≤ 2,500,000 → TER daily (weekly / piece = average per working day); daily > 2,500,000 → Pasal 17 on 50 % | PMK 168 Pasal 12 |
| PPh 21 DTP 2026 | PMK 105/2025: masa Jan–Dec 2026; sectors by KLU (footwear, textile & garment, furniture, leather, tourism); permanent employees with fixed gross ≤ 10,000,000 / month, non-permanent avg ≤ 500,000 / day or ≤ 10,000,000 / month, tested on Jan 2026 (or first month); tax paid in cash to the employee with the wage, not income; bupot + SPT still filed; no 2027 extension found → rate record ends 2026-12-31 | https://jdih.kemenkeu.go.id/api/download/eb1a9dcf-90a3-4ec7-8e43-fe51ab996a49/105%20Tahun%202025.pdf · https://peraturan.bpk.go.id/Details/341778/pmk-no-105-tahun-2025 |
| Coretax bupot | PER-11/PJ/2025: BPMP (monthly, permanent), BP21 (non-permanent / others), BPA1 (annual, permanent; valid NIK); bulk = XML import, DJP templates + Excel-to-XML converters (versions change). XML schema **not verified** (pajak.go.id unreachable) → first version exports XLSX in the converter's columns; XML after checking the current template | https://www.pajak.go.id/id/reformdjp/coretax/template-xml-dan-converter-excel-ke-xml · https://pajakku.com/artikel/perubahan-bupot-dan-spt-masa-pph-2126-di-coretax |
| Deadlines | Pay PPh 21 by the 15th, file SPT Masa by the 20th of the next month | PMK 81/2024 |
| BPJS TK | JHT 3.7 % employer + 2 % employee; JKK 0.24 / 0.54 / 0.89 / 1.27 / 1.74 % by risk class; JKM 0.3 %; JP 2 % + 1 % on wage capped; JKP no extra employer cost (PP 6/2025); JKK 50 % relief (PP 7/2025, PP 36/2025) ended Jan 2026 for wage earners | https://www.bpjsketenagakerjaan.go.id/artikel/18913/artikel-berapa-besaran-iuran-jht-jkk-jkm-dan-jp |
| JP wage cap | 10,547,400 (Jan–Feb 2026), 11,086,300 from 1-3-2026 (BPJSTK letter B/1226/022026, 25-2-2026; rises each March) | https://494075.fs1.hubspotusercontent-na1.net/hubfs/494075/compliance-portal/notification-number-b1226022026.pdf |
| BPJS Kesehatan | 4 % employer + 1 % employee; base floor = UMP/UMK, cap 12,000,000; extra family member +1 % employee; no change in 2026 | Perpres 82/2018 as amended (Perpres 59/2024) · https://finance.detik.com/moneter/d-8287514/daftar-iuran-bpjs-kesehatan-berlaku-1-januari-2026 |
| THR | ≥ 1 month service; ≥ 12 months = 1 month wage (base + fixed allowances); 1–12 months = months ÷ 12 × wage; paid in full ≥ 7 days before the holiday (SE M/3/HK.04.00/III/2026); late fine 5 % | Permenaker 6/2016 · https://www.setneg.go.id/baca/index/terbitkan_edaran_thr_keagamaan_2026_menaker_harus_dibayar_penuh_tak_boleh_dicicil |
| Overtime | Hourly = 1/173 × monthly wage (base + fixed allowances); max 4 h / day, 18 h / week; workday 1st hour 1.5×, next 2×; rest day / holiday 6-day week h1–7 2×, h8 3×, h9–11 4× (shortest day h1–5 2×, h6 3×, h7–9 4×); 5-day week h1–8 2×, h9 3×, h10–12 4×; UU 27/2026 keeps these and adds written / digital order + consent | PP 35/2021 Pasal 26, 31, 32 · https://www.hukumonline.com/klinik/a/cara-hitung-upah-lembur-per-jam-ini-rumusnya!-lt4b7e3965556d3/ |
| Demo data | UMP DKI 2026 = 5,729,876 | https://ekonomi.bisnis.com/read/20251224/12/1939424/ |

Not verified from official text (official sites refused automated fetches): Coretax XML schema, full BPJS JP letter, Perpres BPJS Kesehatan, PP 35/2021 and UU 27/2026 full text.
The TER tables were checked against the official Lampiran in B6.2 (see the TER tables row).

## Odoo
| Checked | Reference | Taken |
|---|---|---|
| 2026-12-20 | Odoo 20.0 documentation *Payroll* (public pages) | Feature list only: structures with rules, batches, payslips with worked days and inputs, accounting entry per batch, payslip PDF. **Dated rate tables, the Indonesian rules, THR wizard, gross-up iteration, Coretax export and all names are Athera's own** |
| 2026-12-20 | Odoo 20 CE `hr` (`hr.version`, `hr.payroll.structure.type`), `hr_work_entry`, `hr_holidays`, `hr_attendance`, `l10n_id` chart on image `20.0-0.16.0` | Everything reused (section 1 of the SPEC) |
| 2026-12-20 | CE tests on image `20.0-0.16.0`: DB `ce_payroll_b6`, `-i l10n_id,hr,hr_holidays,hr_attendance,hr_work_entry --test-tags /hr,/hr_holidays,/hr_attendance,/hr_work_entry` → **0 failed, 0 error(s) of 786 tests** | B6.1 check |
