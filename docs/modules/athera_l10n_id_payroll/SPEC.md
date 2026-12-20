# athera_payroll + athera_l10n_id_payroll — SPEC

Phase 5 step B6 (`docs/PHASE5.md`, Release 2 in infra DECISIONS F: "PPh 21 TER, BPJS Kesehatan + Ketenagakerjaan, THR;
none in CE, build from scratch, size L"). Own app **Penggajian** *(default)*: monthly payslips for Indonesian employees
with PPh 21 (TER every month, Pasal 17 recalculation in December or the last month), BPJS Ketenagakerjaan + Kesehatan,
THR, overtime, unpaid leave, the salary journal entry, payment file and the PPh 21 withholding data for Coretax.
Enterprise has this in `hr_payroll` + `l10n_id_hr_payroll`; CE 20 has no payslip at all. Defaults marked *(default)*
accepted by the owner 2026-12-20 ("ok default"; two modules, gross + gross-up). Every rate, cap and table is checked against the rules in force (`REFERENCES.md`), never
from memory, and is stored as **dated data**, not code. Labour rules follow UU 27/2026 with PP 35/2021 and Permenaker
6/2016 kept by its Pasal 310; new implementing PPs (due by 28-10-2027) become rate / rule updates.

## 0. Two modules *(default)*
| Module | Holds | Why separate |
|---|---|---|
| `athera_payroll` | App *Penggajian*: salary components, payslip runs, payslips, journal entry, payment file, payslip PDF, reports | Country-neutral engine (like CE's split `hr_payroll` / `l10n_xx_hr_payroll`); sellable on its own (market-ready) |
| `athera_l10n_id_payroll` | PTKP, TER tables, Pasal 17 brackets, biaya jabatan, BPJS programs and caps, JKK risk class, PPh 21 DTP, THR, overtime per PP 35/2021, Coretax withholding export, Indonesian payslip layout | Tax and BPJS figures change every year: one module to update; depends on `athera_payroll` + `l10n_id` |

Alternative: one module `athera_l10n_id_payroll` (simpler, not sellable outside Indonesia).

## 1. Existing Odoo first (CE 20, image `20.0-0.16.0`)
| CE already has | Used as |
|---|---|
| `hr.employee`, `hr.version` (contract versions: `wage`, `contract_date_start/end`, `resource_calendar_id`, `structure_type_id`, `marital`, `children`, `identification_id`, `department_id`, `job_id`, `employee_type`) | The pay basis: base wage = `wage` of the version valid in the period; a raise = a new version (CE history kept); joiners / leavers from contract dates; PTKP proposed from `marital` + `children` |
| `hr.payroll.structure.type` (CE: name, default calendar, country) | *Jenis struktur gaji* links to an Athera salary structure (set of components) |
| `resource.calendar` + `resource.calendar.leaves` (public holidays) | Working days for prorata and the overtime day type |
| `hr_holidays` (`hr.leave`, leave types with work-entry type) | Approved unpaid leave days (type flagged *Potong gaji*) deduct pay *(glue `athera_payroll_holidays`, auto-install)* |
| `hr_attendance` (approved overtime hours) | Overtime hours proposed on the payslip *(glue `athera_payroll_attendance`, auto-install)* |
| `hr_work_entry` (`hr.work.entry.type` with `code`, `count_as`, `amount_rate`) | Day / hour types on the payslip worked-days lines (no CE `hr.work.entry` records exist in CE 20) |
| `account` (`account.move`, `account.payment`, `l10n_id` accounts 61100010 Employee Salary, 61100020 Bonus / Benefits, 61100050 Tax Allowance Expense, 61100060 BPJS Expense, 21100040 Salary Deposit, 21210010 Tax Payable PPh 21, 25110020 / 25110110 Accrued BPJS TK / Kes) | Default accounts of the components; one posted entry per run; salary paid by CE payments against the payable |
| `mail` (chatter, templates), `portal`-free internal users | Payslip e-mail with PDF; employees with a user see their own payslips |
| `athera_approvals_hr` (cash advance requests) | Out of scope for the first version: kasbon is an input line *(default)* |

New models and reason: `athera.payroll.component` (CE has no salary rule), `athera.payroll.structure` (components per
structure type), `athera.payroll.run` (monthly batch per company), `athera.payslip` + `athera.payslip.line` /
`.worked` / `.input` (the payslip), `athera.payroll.rate` (dated tables: TER, brackets, PTKP, BPJS rates and caps — so a
new regulation is a data update with a valid-from date), wizard `athera.thr.wizard`.

## 2. Users and access
Groups *(default)*: *Penggajian / Petugas* (prepare and compute runs, see all payslips of allowed companies; implies
*Employees / Officer*) and *Penggajian / Manajer* (confirm and post, cancel, settings, rates, components, reports).
Salary data is sensitive: payslip models and payroll fields on `hr.version` are readable only by these groups; record rule
by company. An employee linked to a user sees only own *confirmed* payslips (*Penggajian → Slip saya*, PDF download).
No portal.

## 3. Features — `athera_payroll`
### 3a. Components and structures
- Component: code, name, kind (*Pendapatan* / *Potongan* / *Kontribusi perusahaan* / *Informasi*), sequence, computation
  (*Tetap dari kontrak*, *Persentase* of another component or of a base, *Input* on the payslip, *Sistem* = computed by
  a localisation method, e.g. `pph21`), flags *Objek PPh 21*, *Dasar BPJS*, *Tunjangan tetap* (counts for THR and
  overtime base), *Tampil di slip*; debit / credit accounts and partner (e.g. BPJS, DJP) for the entry. No Python code in
  data (safety, market-ready).
- Structure: list of components; linked to a CE structure type. Employee-specific fixed amounts (tunjangan jabatan,
  transport, makan) on the contract version tab *Penggajian*.
### 3b. Payroll run and payslips
- *Penggajian → Proses → Baru*: company, period (month), payment date → *Buat slip* = one payslip per employee whose
  contract overlaps the period (filters department / structure type). States run: *Draf* → *Dihitung* → *Dikonfirmasi*
  (entry posted) → *Dibayar* (all payslips paid) / *Dibatalkan*.
- Payslip: employee, contract version(s), worked-days lines (working days, worked, unpaid leave, public holidays),
  inputs (overtime hours, bonus, kasbon, other), computed lines in sequence order. Prorata *(default)*: joiner / leaver
  / raise in the month = wage × working days in each version ÷ working days in the month (company calendar).
  *Hitung ulang* until confirmed; confirm locks; *Batalkan* on a posted payslip reverses its part of the entry
  (manager, confirmation).
- Journal entry *(default)*: one entry per run in a *Gaji* journal (created on install), lines summed per account
  (and per department analytic when the company enables it); net pay credited to Salary Deposit per employee partner
  (CE `work_contact_id`) so payments reconcile per employee.
- Payment: *Daftarkan pembayaran* → CE payments per employee (or one), payslip *Dibayar* when the payable is
  reconciled; *Unduh file transfer* = XLSX / CSV (employee, bank, account number from CE `bank_account_id`, amount)
  *(default: generic file; bank-specific formats out of scope)*.
- Payslip PDF and e-mail (*Kirim slip*, template, PDF attached, per run or per payslip).

## 4. Features — `athera_l10n_id_payroll`
Figures below are named, not fixed: their values and sources live in `REFERENCES.md` and `data/athera_payroll_rate_*.xml`.
### 4a. Employee tax data (contract version tab *Pajak & BPJS*)
Tax category *Pegawai tetap* / *Pegawai tidak tetap* (daily / monthly) / *Bukan pegawai* *(default: first version
covers pegawai tetap + tidak tetap; bukan pegawai = out of scope)*; PTKP status (TK/0…K/3, proposed from `marital`
+ `children`, max 3 dependants, editable with tracking); NIK (16 digits, from `identification_id`, required: NIK = NPWP, no 20 % surcharge; flag *NIK belum valid* applies 120 %); method
*Gross* (employee bears PPh 21) or *Gross-up* (company pays a tax allowance equal to the tax) *(default: both; net
method out of scope)*; BPJS TK / Kes numbers and participation flags; company JKK risk class.
### 4b. PPh 21
- Jan–Nov (and every month for non-final employees): monthly gross (objek PPh 21 components + employer premiums that
  count as income) × TER rate of the employee's category (A / B / C from PTKP) for that gross.
- December, or the month employment ends: annual calculation (gross year − biaya jabatan − employee pension / JHT
  contributions − zakat paid through the employer − PTKP → PKP rounded down to thousand → Pasal 17 brackets) minus TER already withheld this year in this
  company = December tax (may be negative: refund line).
- Gross-up: tax allowance found by iteration until allowance = tax (converges in a few steps; test pins it).
- PPh 21 DTP incentive (government-borne) when the rule in force covers the company's sector (company setting with
  KLU) and the employee's gross is under the cap: tax shown, paid in cash to the employee with the wage as a *PPh 21 DTP* line (not income), eligibility fixed on the
  year's first month, bupot still issued *(default; on only while the regulation is in force, by dated rate: PMK
  105/2025 ends 2026-12-31)*.
- Daily-paid non-permanent employees: daily TER per the rule; monthly-paid non-permanent = TER monthly.
### 4c. BPJS
JHT, JKK, JKM, JP (BPJS Ketenagakerjaan) and Kesehatan: employer and employee shares on the BPJS base (components
flagged *Dasar BPJS*), with the dated wage caps / floors (JP cap changes every March, Kesehatan floor = company UMP/UMK setting); family members beyond the covered count = extra employee
share (input per employee). Employer premiums post to BPJS Expense against Accrued BPJS TK / Kes; employee shares are
deductions on the payslip. Reports *Iuran BPJS* per program per month (amounts to pay) and per employee.
### 4d. THR
*Penggajian → THR → Hitung THR* (wizard): religious holiday date, employees (all / by department / by religion field
added on employee), payment date → THR per employee = THR base (wage + fixed allowances) × service months ÷ 12 when
service is under 12 months, full when 12 months or more, nothing under 1 month; creates a run of type *THR* (same
payslip flow, PPh 21 TER on the THR month's total gross, accounts THR expense / payable). Deadline check: payment date
later than the legal days before the holiday → warning.
### 4e. Overtime
Overtime pay from hours per day type (workday / rest day / public holiday, 5- or 6-day week from the calendar) with the
PP 35/2021 multipliers on hourly wage = monthly overtime base ÷ 173; entered as inputs per day type or proposed from
approved attendance overtime (glue). Employees flagged *Tidak berhak lembur* (managerial) get none.
### 4f. Withholding data for Coretax
Per month: list of PPh 21 withholdings (bukti potong bulanan) and per year / end of employment: the annual form data (A1),
exported in the Coretax bulk-import format when public (else XLSX with the same columns) *(default)*. Filing SPT Masa in
Coretax stays manual. Statuses on the payslip: *Bukti potong diekspor*.

## 5. Relations and buttons
Employee → payslips (smart button, count), contract version → payslips; run → payslips, journal entry, payments
(smart buttons); payslip → leave days and attendance overtime used (glues); THR wizard → THR run. `depends`:
`athera_payroll` = `hr`, `hr_work_entry`, `account`; `athera_l10n_id_payroll` = `athera_payroll`, `l10n_id`; glues
`athera_payroll_holidays` (`hr_holidays`), `athera_payroll_attendance` (`hr_attendance`), auto-install.
Header buttons with statusbar: run *Buat slip*, *Hitung*, *Konfirmasi* (confirmation: posts the entry), *Daftarkan
pembayaran*, *Kirim slip*, *Batalkan*; payslip *Hitung ulang*, *Cetak*.

## 6. Views, search and filter
- Run: kanban by state, list (period, company, employees, gross, net, employer cost, state), form with payslip list.
- Payslip: list with totals (gross, PPh 21, BPJS employee / employer, net), form with worked days, inputs, lines; pivot
  and graph (component × month / department); search: employee, department, period, state, filters *Bulan ini*,
  *Belum dibayar*, group-bys department / period / structure.
- Payslip lines: pivot / graph (payroll register, cost per department, PPh 21 per month, BPJS per program).
- Rates (*Konfigurasi → Tarif*): list per table with valid-from; manager only.
- Menus: *Penggajian → Proses* (Proses gaji, Slip gaji, THR), *Laporan* (Rekap gaji, PPh 21, BPJS), *Slip saya*,
  *Konfigurasi* (Pengaturan, Komponen, Struktur, Tarif).

## 7. Dashboard
App home = runs kanban with figures (last run gross, net, employer cost, employees paid). `overview_figures()` per
company for Insight (HR page, payroll is Release 2 there too): employees paid, gross, net, employer cost, PPh 21, BPJS
(employer / employee) for the last confirmed month — no names (mart rule from Phase 4 HR page).

## 8. Indonesian / market-ready
IDR without decimals, rounding per component (PPh 21 and BPJS rounded to the rupiah), dates `dd/mm/yyyy`, payslip and
UI in Indonesian (English source + `i18n/id.po`); manifest complete, `static/description/`, `GUIDE.md`; clean uninstall
(journal kept when it holds entries). Nothing client-specific hard-coded; rates as data with valid-from.

## 9. Out of scope (first version)
Severance (pesangon / UPMK per PP 35/2021: final payslip takes manual inputs), loans with schedules, PPh 21 for
non-employees and PPh 26 (expatriates), net method, bank-specific transfer files, SPT Masa filing, e-Bupot for other
PPh articles (Release 2 separate item), multi-currency pay, piece-rate pay, timesheet-based pay, payroll in Insight
(follows after B6).

## Checks (`make test`)
TER: the rate for each category at bracket edges equals the table; monthly PPh 21 for a TK/0 and a K/2 employee;
December recalculation = Pasal 17 annual tax − TER withheld (incl. negative = refund line); joiner in July: no annualisation
(PMK 168), biaya jabatan max 500,000 × months worked; leaver's last month does the annual calculation; gross-up allowance = tax; DTP only when sector +
cap + period apply; BPJS shares with base above JP cap and above Kesehatan cap and below the floor; employer JKK / JKM /
Kesehatan premiums counted in gross for PPh 21, JHT / JP not; employee JHT / JP reduce the annual net; THR 12+ months
= base, 6 months = base × 6 ÷ 12, under 1 month = 0, THR month's PPh 21 uses the month's total gross; overtime workday
(first hour, later hours) and rest day for 5- and 6-day weeks; unpaid leave and mid-month raise prorata; run entry
balances and per-account sums = payslip lines; payment reconciles → *Dibayar*; cancel reverses; payslip PDF renders;
employee sees only own confirmed payslips, officer cannot post, other company invisible; view helper (list / form /
kanban / pivot / graph / search, menus open as Petugas), overview figures; clean uninstall.
