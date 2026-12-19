# Athera Payment Follow-up — user guide

Menu *Keuangan → Penagihan*.
- **Penagihan Pembayaran**: customers with overdue invoices, filter *Perlu Ditagih* by default. Each row shows days overdue, overdue
  amount, last and next level. Buttons per row: envelope = send the e-mail of the next level, WhatsApp = open a chat with the level
  text (number 08… is converted to 628…), clock = postpone 7 days, list = the overdue items. Select several rows → *Kirim E-mail*.
- After a reminder the row turns *Beres* until the next level's day is reached (Pengingat 1 after 3 days, Pengingat 2 after 15,
  Peringatan Terakhir after 30). When the customer pays everything and a new invoice becomes overdue, the cycle starts again.
- **Riwayat Penagihan**: every reminder sent (date, customer, level, channel, amount, user); pivot and graph per month.
- Customer form, tab *Penagihan Pembayaran*: *Jangan Ditagih* (blocked), *Tidak Sebelum* date, notes; smart button to the history.
  An invoice can also be excluded alone with CE's *No Follow-up* on its receivable line.
- *Konfigurasi → Tingkat Penagihan* (Finance Manager): days after due date, e-mail template, WhatsApp text with
  `{partner}`, `{amount}`, `{invoices}`, `{company}`.
- *Ikhtisar Keuangan* shows the number of customers to remind.
