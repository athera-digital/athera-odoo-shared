# Athera Payroll — user guide

App *Penggajian*. Who: *Penggajian / Petugas* prepares and computes runs and sees every payslip of the allowed companies
(implies *Employees / Officer*); *Penggajian / Manajer* confirms (posts the entry), cancels, registers payments, exports
files and maintains components, structures and settings. An employee with a user sees only own confirmed payslips under
*Slip Saya*. SPEC and references: `docs/modules/athera_l10n_id_payroll/`.

1. **Settings** (*Penggajian → Konfigurasi → Pengaturan*): *Jurnal Gaji* (empty: journal GAJI is created on the first
   run) and *Akun Utang Gaji* (net pay per employee; with the Indonesian module: 21100040 Salary Deposit).
2. **Components** (*Konfigurasi → Komponen Gaji*): kind (pendapatan / potongan / kontribusi perusahaan / informasi),
   computation (upah kontrak, jumlah tetap dari kontrak, persentase, input slip, dihitung sistem), flags (objek PPh,
   pengurang pajak, dasar BPJS, tunjangan tetap, prorata) and the debit / credit accounts per company.
3. **Structures** (*Konfigurasi → Struktur Gaji*): the components a payslip computes; link one to a CE structure type.
4. **Employee** (form → tab *Gaji*): wage and contract dates in the CE tab *Payroll*; salary structure and fixed
   allowances per contract version (a raise = a new CE version; allowances are copied to it).
5. **Run** (*Penggajian → Proses Gaji → Baru*): month, payment date, optional departments / structure types →
   *Buat Slip* → enter inputs (bonus, kasbon, …) on the payslips → *Hitung* → check → *Konfirmasi* (manager: numbers the
   payslips and posts one journal entry; joiners, leavers and raises are paid by working days; unpaid leave from Time Off
   is deducted).
6. **Pay**: *Catat Pembayaran* (standard payment wizard on the net pay lines; a payslip becomes *Dibayar* when its line
   is reconciled), *File Transfer* (CSV: name, bank, account number, holder, amount), *Kirim Slip* (e-mail with PDF).
7. **Corrections**: *Batalkan Slip* on one confirmed, unpaid payslip posts a reversing entry; *Batalkan* on the run
   reverses the whole entry. Paid payslips: unreconcile the payment first.
8. **Reports** (*Laporan*): *Ringkasan* per company, *Rekap Gaji* (component × month pivot / graph), *Biaya per
   Departemen* (set *Akun Analitik Penggajian* on departments to book the cost there).
