# athera_fnb — references (T4: rule sources and feature references; no code copied)

| Checked | Reference | Taken |
|---|---|---|
| 2026-12-16 | BPRD DKI, *Jenis dan Tarif Pajak Daerah berdasarkan Peraturan Terbaru 2024* (https://bprd.jakarta.go.id/artikel/jenis-dan-tarif-pajak-daerah-berdasarkan-peraturan-terbaru-2024); Bapenda DKI, *Apa sih PBJT?* (https://bapenda.jakarta.go.id/artikel/apa-sih-pbjt-apa-bedanya-dengan-pb1-simak-penjelasannya) | PBJT makanan dan/atau minuman replaces PB1 (UU 1/2022 HKPD); DKI rate 10 % (Perda DKI 1/2024); UU HKPD caps the rate at 10 %, each region sets its own → rate is a company setting |
| 2026-12-16 | BPRD DKI, *Ketentuan dasar pengenaan PBJT pada Pergub Nomor 35 Tahun 2024* (https://bprd.jakarta.go.id/artikel/ketentuan-dasar-pengenaan-pbjt-pada-pergub-nomor-35-tahun-2024, 2024-10-28) | Base = amount received by the provider (Pasal 2); service charge is included in the base (Pasal 8); a bill without a tax amount is deemed tax-included (Pasal 9) |
| 2026-12-16 | DDTCNews 2024-01-14 citing Perda DKI 1/2024 Pasal 45 ayat (2) huruf a (https://news.ddtc.co.id/berita/daerah/1799846/threshold-pajak-restoran-di-dki-jakarta-naik-jadi-rp42-juta-per-bulan) | DKI threshold: sales up to Rp42 m per month are not a PBJT object (shown as a note in the recap, not enforced: other regions differ) |
| 2026-12-16 | DJP, *Jangan Keliru, Pajak Makanan di Restoran Bukanlah PPN* (https://pajak.go.id/en/node/64061), *Poin-Poin Penting dalam UU HPP* (https://pajak.go.id/en/node/74861) | Food and drinks served by restaurants are not a PPN object (UU PPN Pasal 4A, regional tax instead) → no PPN on menu items |
| 2026-12-16 | Odoo 20 CE `pos.preset` service fee, `pos_mrp` kit BoM, `stock_account` AVCO | Service charge and ingredient consumption come from CE; `athera_fnb` only reports |

**Open:** the texts of Perda DKI 1/2024 and Pergub 35/2024 (JDIH) were not read; discount treatment in the base is inferred from "amount received" (Pasal 2). Check before a client files PBJT with these figures. Other regions: check their Perda at onboarding.
