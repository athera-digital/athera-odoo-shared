# Athera Rental — user guide

App *Sewa*. Who: *Sewa / User* works on own rental orders, picks up and returns (implies *Sales / User: Own Documents
Only* and *Inventory / User*); *Sewa / Manager* sees all, configures products, prices and settings, overbooks, waives
late fees and sees the reports.

1. **Settings** (*Sewa → Konfigurasi → Pengaturan*): *Masa toleransi* (default 1 hour: a started day within it is not
   charged, and a return within it is not late), *Izinkan overbooking*, *Akun deposit* (a liability account; required
   when products have a deposit), *Pengingat pengembalian lewat e-mail* (off by default).
2. **Products** (*Sewa → Produk*): a storable product with *Dapat disewakan* ticked; tab *Sewa*: prices (duration +
   unit hour / day / week / month), *Waktu persiapan* (hours a unit stays blocked after each return), *Denda per jam* /
   *Denda per hari* (empty: the price of one hour / one day), *Deposit jaminan per unit*. Without price lines the sales
   price counts per day. Track by serial number to rent specific units. Put the units in stock with a normal inventory
   adjustment.
3. **New rental** (*Sewa → Pesanan → Pesanan sewa → Baru*): customer, *Periode sewa* (ambil s.d. kembali), rental
   products. The price is the cheapest combination of price lines covering the period (e.g. 9 days = 1 week + 2 days;
   see *Rincian harga*); a pricelist discount applies on top. After changing the period press *Perbarui harga sewa*.
   Column *Ketersediaan* warns when units are short. Optionally reserve serials (*Nomor seri dipesan*).
4. **Confirm**: refused when not enough units are free over the period plus preparation time (managers may confirm when
   overbooking is allowed). A *Deposit jaminan* line (no tax, deposit account) is added. No delivery order is created.
   Invoice as a normal sales order (rental lines invoice the ordered quantity).
5. **Pick-up** (*Ambil*): quantities and serials per line, time, condition note → an internal transfer stock →
   *Disewa*; status *Diambil*. Print *Tanda terima pengambilan sewa* (Print menu). A serial already out is refused.
6. **Return** (*Kembali*): quantities and serials back, damaged units (+ serials, damage fee, note) → transfer
   *Disewa* → stock, damaged units → *Rusak*. A late return adds a *Denda keterlambatan* line (hours when under one day,
   days otherwise, after the grace time); a manager may untick *Kenakan denda*. When everything is back: status
   *Dikembalikan* and the deposit is refunded by a posted credit note (or the uninvoiced deposit line is set to 0).
   Print *Tanda terima pengembalian sewa*. Partial pick-ups and returns are allowed.
7. **Late and reminders**: the hourly job *Sewa: keterlambatan dan pengingat* flags rentals past their return
   (+ grace) as *Terlambat* with an activity for the salesperson, and e-mails reminders about a day before the return when
   enabled. *WhatsApp* opens wa.me with a reminder text.
8. **Schedule** (*Pesanan → Jadwal*): calendar of rental lines (return + preparation), filter by product.
9. **Reports** (managers): *Ringkasan* per company (pick-ups / returns today, late, active, utilisation, revenue and
   deposits held this month), *Analisis sewa* (pivot / graph), *Utilisasi* (unit-hours per product).
10. **Customer portal**: the order page shows the rental period, duration and status.

Not automated: PPh 23 on equipment rental (withheld by the customer; record it on the payment), multi-period or
recurring rentals, delivery to the customer's site.
