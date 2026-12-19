# athera_accounting — references (T4: feature reference only, no code copied, no dependency; Enterprise code never read)

| Checked | Reference | Feature taken |
|---|---|---|
| 2026-12-19 | Odoo 20 CE `account` in image `athera-odoo:20.0-0.13.0`: `views/account_menuitem.xml`, `security/account_security.xml`, `models/company.py` lock dates, `account.lock_exception`, `account.secure.entries.wizard` | Menus re-parented, groups implied, lock-date fields and exceptions used as public CE behaviour |
| 2026-12-19 | https://www.odoo.com/documentation/19.0/applications/finance/accounting/reporting/year_end.html (public docs) | That lock dates are set from an accounting menu, hard lock is irreversible, prior-year result is allocated by a manual entry from current-year earnings to equity/destination accounts |
| 2026-12-19 | https://www.odoo.com/documentation/19.0/applications/finance/accounting/get_started.html (public docs) | That Accounting is a separate app from Invoicing (general product knowledge) |
