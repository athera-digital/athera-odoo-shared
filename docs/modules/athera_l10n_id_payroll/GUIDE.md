# Athera Indonesia Payroll — user guide

Adds the Indonesian rules to *Penggajian* (`athera_payroll`, guide in `docs/modules/athera_payroll/GUIDE.md`).

1. **Settings** (*Penggajian → Konfigurasi → Pengaturan → Indonesia*): *Kelas Risiko JKK*, *Upah Minimum (UMP/UMK)*
   (floor of the BPJS Kesehatan base), *PPh 21 DTP* (tick only when the company's KLU is covered by the DTP regulation
   in force), *Isi Akun* (puts the l10n_id accounts on every component and creates *Piutang Kasbon Karyawan* 11210060 for
   cash-advance repayments, which the l10n_id chart lacks; done automatically at install).
2. **Employee** (tab *Gaji*): structure *Indonesia: Karyawan Bulanan* (or *Pekerja Harian* with a daily wage), *Kategori
   Pajak*, *Status PTKP* (proposed from marital status + children, max 3; the status at the start of the year counts),
   *Metode Pajak* gross / gross-up, BPJS participation and numbers, extra BPJS Kesehatan family members, *Tanpa Upah
   Lembur*, religion (for THR). The NIK (16 digits, *No. Identitas*) is required; *NIK Belum Tervalidasi* applies 120 %.
3. **Monthly run**: PPh 21 = TER rate (A / B / C from PTKP) on the month's gross (wage, allowances, overtime, bonus,
   employer JKK + JKM + BPJS Kesehatan); December, or the month a contract ends, recalculates the year with Pasal 17
   (biaya jabatan 5 % max 500,000 per month worked, employee JHT + JP and zakat deducted) minus the PPh 21 already
   withheld; a negative result is a refund line. Gross-up adds *Tunjangan Pajak* equal to the tax. DTP pays the tax to
   the employee as a separate line while the regulation is in force.
4. **Overtime** (payslip tab *Lembur*): date and hours per day; the day type (hari kerja / istirahat / libur resmi from
   the calendar and public holidays) sets the PP 35/2021 multipliers on (wage + fixed allowances) ÷ 173. With
   Attendances, validated overtime is filled in at every compute.
5. **THR** (*Penggajian → Proses Gaji → THR → Hitung THR*): holiday date, optional religion / departments → a THR run
   with wage + fixed allowances × months of service ÷ 12 (full from 12 months, none under 1 month); PPh 21 TER on the
   month total. A warning shows when the payment date is later than 7 days before the holiday.
6. **Coretax** (run, manager): *Daftar Bupot PPh 21* = XLSX with a monthly sheet (BPMP) and a yearly sheet (BPA1) in the
   columns of the DJP converter; import through the converter in Coretax. Payslips are marked *Bupot Diekspor*.
7. **Rates** (*Konfigurasi → Tarif*, manager): TER tables, Pasal 17, PTKP and BPJS parameters with valid-from dates.
   For a new regulation add a record with the new date and close the old one — no code change. Re-check every January
   (PTKP, DTP) and March (JP cap).
