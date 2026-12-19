# Athera Approvals — user guide

App *Persetujuan*. Groups: *Persetujuan / Pengguna* (make requests, approve when asked) and *Manajer* (all requests, types,
force approve).

1. **Types** (*Konfigurasi → Jenis Persetujuan*): which fields a request needs (contact, date, period, amount, quantity,
   reference, location, products, document), approvers with **level** and **minimum amount** (e.g. supervisor level 1 for all
   amounts, director level 2 from Rp 5.000.000), minimum approvals, and the mode *Bertingkat* (one level after the other) or
   *Bebas urutan*.
2. **Request** (*Ikhtisar → Ajukan Baru*): fill the fields, attach documents, *Ajukan*. Approvers get an activity when it is
   their turn.
3. **Approve / refuse** (*Untuk Disetujui*): *Setujui* or *Tolak* (with a reason). *Tarik Kembali* undoes your own decision
   while the request is still waiting.
4. **Purchase orders** (Purchase installed): a type *Persetujuan PO* with a minimum amount sends larger POs to *To Approve*
   with a request; approving the request approves the PO. A *Permintaan Pembelian* request, once approved, makes RFQs
   (*Buat RFQ*), one per vendor.
5. **Outgoing payments** (Invoicing installed): a type *Persetujuan Pembayaran* blocks *Confirm* on matching payments until
   the request (*Minta Persetujuan*) is approved.
6. **Requester's manager** (Employees installed): option *Atasan karyawan* on a type adds the requester's manager as
   the first approver.
