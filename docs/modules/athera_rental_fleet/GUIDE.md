# Athera Rental - Fleet — user guide

Installs by itself when *Sewa* (`athera_rental`) and *Armada* (`fleet`) are installed. *Sewa / User* also gets
*Armada / Officer*; *Sewa / Manager* links vehicles, sets km / fuel prices and may waive fees.

1. **Rental product** (*Sewa → Produk*): e.g. "Avanza lepas kunci", storable, tracked by serial, *Dapat disewakan*,
   day / week / month prices; tab *Sewa*: *Km termasuk per hari* (0 = unlimited), *Harga per km lebih*, *Biaya BBM per
   1/8 kurang*.
2. **Vehicle** (*Sewa → Kendaraan* or *Armada*): plate, model; button *Buat Unit Sewa* creates the serial (name = plate)
   on the rental product and puts it in stock. Or pick an existing serial in *Unit Sewa*.
3. **Documents**: add *Kontrak* of type **STNK**, **KIR** and **Asuransi Kendaraan** with the expiry date. When the
   last STNK or KIR expires before a rental's return, the vehicle is not offered; renew = add a new contract.
   Missing / expired insurance only shows a warning on the order line.
4. **Service**: a Fleet service in state *Running* (or *New* with dates in the period) blocks the vehicle.
5. **Rental order**: as in Athera Rental; column *Kendaraan* on the lines explains blocked vehicles. Tick *Dengan
   sopir* and choose the drivers (employees tagged **Sopir**); on confirm the line *Jasa sopir* = days × drivers is
   added at the price of product *Jasa Sopir (sewa)* (*Sewa → Konfigurasi → Pengaturan → Harga jasa sopir dan lembur*).
   A driver on another open rental in the same period is refused (managers may overbook when allowed).
6. **Pick-up**: choose the serials; the table *Kendaraan* asks the odometer (not lower than the last one) and the fuel
   (0/8–8/8). **Return**: odometer and fuel again; on validate the extra km (km driven − km per day × rented days) and
   the fuel short (eighths × fee) are added as lines. Managers may untick *Tagih kelebihan km, BBM dan lembur* (logged in
   the chatter).
7. **Driver overtime**: hours on the last day beyond *Jam kerja sopir per hari* (default 12): returned − pick-up −
   (days − 1) × 24 h − 12 h, × drivers, at the price of *Lembur Sopir per Jam (sewa)*.
8. **Reports**: *Sewa → Pesanan → Jadwal Sopir* (calendar), *Sewa → Laporan → Pemakaian Kendaraan* (km per vehicle per
   month), fleet figures on *Ikhtisar*; receipts print plate, odometer and fuel.
