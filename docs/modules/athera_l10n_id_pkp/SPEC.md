# athera_l10n_id_pkp — SPEC

Non-PKP companies (not a Pengusaha Kena Pajak) charge no PPN. Odoo Community 20 already has the setting *Not Subject to VAT* (`res.company.vat_disabled`, Indonesian *Tidak Kena PPN*) but offers it only in the EU and Switzerland (`_compute_vat_disabled_available`). This module makes it available for companies whose country is Indonesia; everything else is CE behaviour. Decision: athera-infra `docs/DECISIONS.md` F, 2026-12-22.

## Why
Loading the l10n_id chart for a new company gives its default PPN to every product shared between companies that already has a tax (CE `_post_load_data`), so a non-PKP company in a multi-company database got PPN on shared fee products (rental demo, Phase 6 R.4).

## Behaviour (per root company)
- On: the chart's PPN sales taxes (l10n_id template, type sale) are deactivated — not every sales tax as CE `_inverse_vat_disabled` does, so regional taxes such as PBJT (`athera_fnb`) stay active — its default sales tax is cleared (l10n_id gives no "no VAT" tax). Shared products then show no PPN for that company; customer invoice lines take the company default sales tax (none) instead of the product's.
- Off again: those PPN taxes are activated and the chart's default sales tax comes back.
- Purchase taxes are not changed. Other companies keep their PPN. A branch follows its parent.

## Where
Accounting → Configuration → Settings → Taxes → *Tidak Kena PPN*. Onboarding rule `fin.non_pkp` installs the module and turns it on when the client answers *Belum PKP*.

## Checks (tests)
Available for an Indonesian company; without the setting the second company gets PPN on a shared product (the gap); with it: no sales tax of that company, none on the shared product, the PKP company keeps its PPN, an invoice of the shared product has no tax (total = price), a new product created in that company has no tax, a non-chart sales tax (PBJT) stays active on and off; turning it off restores tax and default.
