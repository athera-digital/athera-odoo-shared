# Athera Helpdesk — user guide

App *Helpdesk*. Groups: *Helpdesk / Pengguna* (work on tickets of the teams they can see) and *Manajer* (all teams,
configuration, reports). Customers use the portal (*Tiket Saya*).

1. **Working hours**: SLA time counts the working hours of the team's calendar (Settings → Technical → Working Schedules)
   in the **company's timezone**. Use a calendar with fixed hours (e.g. Mon–Fri 08:00–12:00 and 13:00–17:00) and add
   public holidays as calendar leaves. For a round-the-clock policy pick a 24-hour calendar on the policy.
2. **Team** (*Konfigurasi → Tim Helpdesk*): members (empty = every Helpdesk user), visibility, team leader, e-mail alias
   (e.g. `support@yourdomain`), stages, SLA policies on/off, ratings, portal (open for new tickets, customers may close),
   automatic closing after N days without activity, assignment *Manual* or *Merata tiket terbuka*.
3. **Stages** (*Konfigurasi → Tahap*): order, *Tahap Tutup* (closed), e-mail on entering, rating request (closed stages).
   *Bawaan untuk Tim Baru* puts a stage on every new team.
4. **SLA policies** (*Konfigurasi → Kebijakan SLA*): team, minimum priority, tags, customers, **customer tags**, target
   *Respons pertama* (an internal user writes to the customer; notes do not count) or *Mencapai tahap*, time in working
   hours, excluded stages (e.g. *Menunggu Pelanggan*). Example per segment with customer tags *Segmen UMKM / Mid /
   Corporate*:

   | Policy | Customer tag | Priority | Target | Time | Calendar |
   |---|---|---|---|---|---|
   | UMKM respons | Segmen UMKM | any | First response | 4 h | Mon–Fri 09–17 |
   | UMKM kritis | Segmen UMKM | Urgent | Reach *Selesai* | 16 h (2 days) | Mon–Fri 09–17 |
   | Mid respons | Segmen Mid | any | First response | 2 h | Mon–Sat 08–18 |
   | Mid kritis | Segmen Mid | Urgent | Reach *Selesai* | 10 h (1 day) | Mon–Sat 08–18 |
   | Corporate respons | Segmen Corporate | any | First response | 0.5 h | 24 h |
   | Corporate kritis | Segmen Corporate | Urgent | Reach *Selesai* | 4 h | 24 h |

5. **Tickets** (*Tiket → Tiket Saya / Semua Tiket*): kanban by stage; *Ambil* assigns to you, *Tutup* closes, *Buka Lagi*
   reopens. The SLA tab shows each policy's deadline and status (*Berjalan / Tercapai / Gagal*); a missed deadline creates
   an activity for the assignee (or the team leader).
6. **Portal**: customers see their company's tickets under *Tiket*, create new ones (*Tiket Baru*), reply in the chatter
   and close them when the team allows it.
7. **Reports** (*Laporan*): tickets analysis (working hours to first response and to close), SLA status analysis,
   customer ratings, figures per company.
