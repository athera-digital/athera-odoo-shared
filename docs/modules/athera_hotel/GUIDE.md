# Athera Hotel — user guide

App *Hotel*. Who: *Hotel / Housekeeping* sees only the room board and changes room status (no folio amounts, no guest ID
data); *Hotel / Resepsionis* makes reservations, checks guests in and out, adds charges and takes payments (implies
*Sales / User: All Documents* and *Invoicing*); *Hotel / Manajer* also sets up room types, rooms and rates, runs the night
audit, overbooks a room type, waives no-show fees, marks rooms *Diperiksa* and sees the reports.

1. **Settings** (*Hotel → Konfigurasi → Pengaturan*): *Tanggal hotel* (the business date, starts at install), check-in /
   check-out time (default 14:00 / 12:00), *Biaya no-show* (default on), *PBJT Jasa Perhotelan*: rate (max 10 %) and
   *Buat Pajak PBJT* — one PBJT tax per company covers food / drink (FnB) and rooms. A PKP hotel adds PPN to the room
   types instead.
2. **Room types** (*Konfigurasi → Tipe kamar*): a service product with *Tipe kamar* ticked; the sales price is the price
   per night, invoicing on delivered nights is forced and the PBJT tax replaces the default sales tax. Tab *Hotel*:
   capacity, *Extra bed per malam*. Seasons, weekends and corporate rates are pricelist rules; the rule valid on the
   arrival date prices the whole stay.
3. **Rooms** (*Konfigurasi → Kamar*): number, floor, room type, features. Tab *Rusak*: out-of-order periods (from –
   until) take the room out of availability; refused while guests are booked in it.
4. **Reservation** (*Front Office → Reservasi → Baru*): booker, *Menginap* (tiba s.d. berangkat), *Sumber reservasi*
   (walk-in, telepon / WA, OTA, travel agent, korporat, website; OTA / agent name and commission are a memo), tab
   *Kamar*: one line per room (room type, optional room, guests, extra bed). Each room makes one folio line (quantity =
   nights). Changing the dates on a quotation updates and re-prices the lines. A banner warns when rooms are short and
   when a stay is longer than 30 nights (not a hotel service for PBJT). *City ledger* (default for korporat / travel
   agent): the invoice goes to that company and is paid later.
5. **Confirm**: refused when a room type is short (a manager may overbook a room type); a room is never booked twice.
   *Kirim konfirmasi reservasi* (e-mail with PDF) and *WhatsApp* send the confirmation. A deposit is a normal down
   payment, or taken at check-in.
6. **Check-in** (button on the reservation or the room line): from the arrival date while the stay lasts (for an early
   check-in change the arrival first). Choose a free room (clean rooms first; a dirty room asks for a tick), register the
   main guest (nationality, ID type and number — a passport for a foreign guest — birth date, scan), optional deposit +
   how it is paid. Prints the *Kartu registrasi tamu*.
7. **Extras**: *Tambah tagihan* on an in-house room adds any product (minibar, laundry, transport) to the folio with the
   room number. With Point of Sale, restaurant orders paid with a *Tagih ke kamar* method (Customer Account type, *Tagih
   ke kamar* ticked) are linked to the guest's stay — choose the in-house guest as customer; other customers are refused.
   The folio shows them under *Tagihan kamar*; revenue and PBJT stay in the POS session.
8. **Night audit** (*Front Office → Audit malam*, manager, once a night): posts one night on every in-house room, marks
   guests who did not arrive *No-show* (first night charged unless the manager unticks *Tagih biaya no-show*), writes the
   audit record and moves the hotel date one day. The same date twice and a future date are refused; guests past their
   departure are listed as warnings.
9. **Check-out** (reservation or room line): shows nights posted, extras, deposits, POS room charges and *Dibayar
   sekarang*. When the last room leaves: final invoice of the nights actually stayed + extras − deposit, posted and paid
   with the chosen journal (cash, bank, QRIS statis); refused with an open balance unless *City ledger*. POS room charges
   are always paid by the guest. The room becomes *Kotor* with a *Bersihkan kamar* activity.
10. **Housekeeping** (*Hotel → Housekeeping*): board by floor (Bersih, Kotor, Diperiksa, Rusak, Terisi), filters *Check-in
    hari ini* / *Check-out hari ini*, buttons on each card; *Diperiksa* only by a manager. Print *Kamar yang harus
    dibersihkan* from the list.
11. **Reports**: *Okupansi* per day (rooms available without out-of-order rooms, sold, occupancy, ADR, RevPAR),
    *Pendapatan kamar* (pivot per source / room type / month), *Audit malam*, and *Tamu asing (APOA)*: foreign guests to
    report in the Imigrasi APOA application within 24 hours of check-in — *Ekspor XLSX*, then *Tandai sudah dilaporkan*.
    *Front Office → Ringkasan* shows today's arrivals / departures / in house, free rooms tonight, dirty rooms, unreported
    foreign guests and the month's occupancy, ADR, RevPAR, room revenue and open city ledger
    (`athera.hotel.overview.overview_figures()` for Insight).
12. **Taxes**: room nights and extras with the PBJT tax land in the FnB *PBJT* recap; PPh Final UMKM from the posted
    turnover (`athera_l10n_id_pph_final`).
