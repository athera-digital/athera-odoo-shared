# Athera Rental - Monthly Contracts — user guide

Installs by itself with *Sewa* (`athera_rental`) and *Langganan* (`athera_sale_recurring`).

1. **Product**: the rental product (e.g. "Innova kontrak") is also *Berulang* with a price per plan (tab *Langganan*),
   e.g. *Kontrak 12 bulan* = 9,000,000 per month. Confirming a contract whose rental product is not recurring is
   refused.
2. **Plan** (*Langganan → Konfigurasi → Paket*): every 1 month, *Masa minimum* 12 periods (0 = open-ended), renewal
   automatic or manual, invoice mode.
3. **Contract** (*Sewa → Pesanan → Baru*): tick *Sewa*, choose the plan and *Tanggal mulai*. Pick-up = start date
   08:00, return = last day of the term 17:00 (open-ended: until closed). Reserve the serial (e.g. the plate) on the
   line if wanted. Confirm: availability is checked for the whole term, the first period invoice is made with the
   deposit; next periods by the daily job (*Langganan*).
4. **Pick-up / return**: as for any rental (with `athera_rental_fleet`: odometer and fuel). Fees at the final return
   (late, damage, km, fuel) are invoiced with *Buat Faktur* or the next period invoice.
5. **Renewal**: automatic → the daily job extends the end date and the return date. Manual → the renewal quotation
   only invoices the next term (no pick-up); confirming it extends the return date of the original contract (refused
   when the unit is booked after the end).
6. **Early close** (*Tutup*, managers inside the minimum term): the return date moves to the close date; return the
   unit with the return wizard.
7. **Swap unit** (button *Ganti Unit* while picked up): choose the unit out and a free unit of the same product; the
   first goes back to stock, the replacement goes out on the same line, chatter logs both transfers.
