# Athera Subscriptions — user guide

App *Langganan*. Who: *Langganan / User* works on own subscriptions (implies *Sales / User: Own Documents Only*);
*Langganan / Manager* sees all, closes inside the minimum term, configures plans, prices and close reasons, and sees the
reports. Invoices are made with sudo, so salespeople need no accounting rights.

1. **Plans** (*Langganan → Konfigurasi → Paket berulang*): period (*Setiap* N minggu / bulan / tahun), *Waktu tagihan*
   (*Di muka* = invoice on the first day of each period, *Di akhir periode* = on its last day), *Mode tagihan* (draft,
   posting, posting + e-mail; optional e-mail template), *Masa kontrak minimum* (periods; 0 = open-ended), renewal
   (*Otomatis* or *Manual* with a renewal quotation N days before the end), *Hentikan bila belum dibayar* (days overdue;
   0 = never), *Pelanggan boleh menghentikan di portal*. Data: *Bulanan*, *Tahunan*.
2. **Products** (*Konfigurasi → Produk berulang*): tick *Produk berulang* (services, or goods invoiced on ordered
   quantities); tab *Harga berulang*: a price per plan. Without a line the normal price (pricelist included) is used for
   each period. Taxes (PPN) are the product's taxes.
3. **New subscription**: *Langganan → Langganan → Baru* (or any quotation with a *Paket berulang*): customer, plan,
   recurring products and one-off products (e.g. setup fee), *Tanggal mulai* in tab *Langganan* (default: confirm date).
   Send / sign / confirm as a normal quotation. On confirm: state *Berjalan*, end date = start + minimum term, and with
   a prepaid plan the first invoice (period 1 + one-off lines) is made at once.
4. **Daily job** (*Langganan: tagihan periode, perpanjangan dan penghentian*, 06:00 WIB): makes every due period
   invoice (line label `Produk — dd/mm/yyyy s.d. dd/mm/yyyy`), catches up missed days, never invoices a period twice;
   renews or ends subscriptions at their end date; creates manual renewal quotations; closes subscriptions with an invoice
   overdue longer than the plan allows (reason *Tidak bayar*). *Buat tagihan periode ini* runs it for one subscription.
5. **Pause / resume**: *Jeda* stops invoices (MRR unchanged); *Lanjutkan* restarts the periods on the resume date when
   the next period has already begun, so paused periods are never invoiced.
6. **Close**: *Hentikan* → today, end of the current period, or a date; reason; note. A future date is kept and the daily
   job closes on that day; no period starting after it is invoiced. Inside the minimum term only managers may close.
   Customers close in the portal (*Akun saya → Sales order*) at the end of the current period (never inside the minimum
   term) when the plan allows it, picking a reason marked *Bisa dipilih pelanggan*.
7. **Renew**: automatic plans move the end date one term on. Manual plans get a renewal quotation (or press
   *Perpanjang*); confirm it and the old subscription closes on its end date (*Diperpanjang*), the new one starts the next
   day. Without a confirmed renewal the subscription closes on its end date (*Kontrak berakhir*).
8. **Change** (*Ubah langganan*): a change quotation with the current recurring lines; edit quantities, add or remove
   products, confirm. The subscription takes the new quantities. Prepaid plans: added quantities are invoiced pro rata for
   the days left in the current period (one invoice); removed quantities count from the next period (no credit note).
9. **Reports** (managers): *Ringkasan* per company (MRR, ARR, active, new / churned MRR this month, churn last month,
   unpaid, renewals in 30 days), *Analisis langganan* (pivot / graph), *Rincian MRR* (log per event; the line graph is
   cumulative = MRR over time), *Churn per bulan* (opening, new, expansion, contraction, churn, closing, churn rate =
   churned ÷ opening MRR), *Retensi* (subscriptions still active N months after their start month).
10. **Deferred revenue**: with *Athera Deferred Revenue* installed and its accounts set, period lines carry the period
    dates, so a yearly prepaid invoice is recognised month by month.
