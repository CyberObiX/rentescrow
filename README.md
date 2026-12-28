# RentEscrow

Rent paid into escrow and released to the landlord one month at a
time: the tenant cannot lose a whole year upfront, and the landlord
is paid every month the tenancy runs. A dispute freezes the next
release until it is resolved — either the releases resume, or the
remaining escrow is refunded to the tenant — and every deposit,
release, dispute and refund is written to a transparent ledger
anyone can audit.

## The problem

Tenants often pay a full year of rent upfront — and then the
landlord disappears, or the house is not as promised and the money
is already gone. Landlords have the mirror problem: a tenant moves
in and never pays. An escrow arrangement fixes both sides at once:
the tenant pays the whole term into escrow, the escrow releases
one month's rent to the landlord each month (minus a small fee),
and either side can raise a dispute that freezes the next release
until it is resolved.

This tool shows how such an escrow would work: six rental
agreements with property, tenant, landlord, monthly rent and term,
a monthly release schedule for each one, per-agreement totals
(deposited, released, fees, received by the landlord, refunded,
held), a timestamped ledger of every deposit, release, dispute
and refund, a dispute flow (raise → hold release → resolve →
release or refund), and an audit report that flags discrepancies
with a plain-language explanation of each one.

## What it checks

| Check | Why it matters |
| --- | --- |
| Agreement list & status | Every agreement's property, tenant, landlord, monthly rent, term, and whether it is ACTIVE, in DISPUTE or COMPLETED |
| Held vs released | How much is still held in escrow and how much has been released, per agreement — so both sides can see where the money is |
| Monthly release schedule | Which month is due when, what the landlord receives after the 1% demo fee, and whether each month is RELEASED, SCHEDULED, HELD (dispute) or REFUNDED |
| Ledger | Every deposit, release, dispute and refund as a timestamped entry anyone can audit |
| Dispute flow | Raise a dispute and the next release is frozen; resolve it and either the releases resume or the remaining escrow is refunded to the tenant |
| OVER_RELEASE | More rent released for an agreement than the tenant ever deposited into escrow |
| RELEASE_WHILE_DISPUTED | A monthly release recorded after a dispute was raised and before it was resolved — a dispute freezes the next release |
| FEE_MISMATCH | The fee recorded on a release is not the stated demo fee (1% of the release amount) |
| HELD_MISMATCH | The agreement's recorded held balance does not equal deposit minus releases minus refunds, as the ledger shows |

The DEMO escrow in this project is 6 fictional agreements. The
demo fee is **1% of each monthly release**, stated as a demo fee.
Four discrepancies are planted on purpose so the audit has
something to catch:

- **RE-002:** the tenant raised a dispute on 2026-04-15 (leaking
  roof, landlord not repairing), but a 4th monthly release still
  went out on 2026-05-01 while the dispute was open.
- **RE-003:** 8 of 12 months released, but the month 5 release
  records a fee of ₦0 instead of the 1% demo fee (₦1,200).
- **RE-004:** the 12-month term finished, but a 13th release went
  out — ₦250,000 more released than the tenant ever deposited.
- **RE-005:** a dispute resolved in the tenant's favour — the
  remaining ₦400,000 was refunded — but the agreement still
  records ₦400,000 as held, so the recorded balance is stale.

## Install

No dependencies — Python 3.10+ standard library only.

```bash
git clone https://github.com/CyberObiX/rentescrow.git
cd rentescrow
```

## Run

**Command line — the built-in DEMO example (escrow summary + audit):**

```bash
python cli.py --example
```

**Command line — one view at a time:**

```bash
python cli.py --summary
python cli.py --agreement RE-001
python cli.py --schedule RE-001
python cli.py --ledger
python cli.py --disputes
python cli.py --audit
```

**Command line — interactive (menu prompts for everything, including a dispute-flow simulation):**

```bash
python cli.py
```

**Command line — JSON output:**

```bash
python cli.py --example --json
python cli.py --agreement RE-002 --json
```

**Web UI:**

```bash
python app.py
# open http://127.0.0.1:8024
```

The web UI has pages for the escrow book, an agreement detail
(pick an agreement from the dropdown — detail, disputes, release
schedule and that agreement's ledger), the full ledger, the
disputes and the audit report.

## Example

```bash
$ python cli.py --example

RentEscrow — escrow book summary (DEMO data)
================================================================
Agreements: 6 | ACTIVE: 3 | In dispute: 1 | COMPLETED: 2
Demo fee: 1% of each monthly release
Total deposited into escrow: ₦11,400,000
Total released to landlords (gross): ₦5,960,000
Total demo fees charged: ₦58,400
Total received by landlords (net): ₦5,901,600
Total refunded to tenants: ₦400,000
Total still held in escrow (ledger): ₦5,040,000
Total held as recorded on the agreements: ₦5,440,000 — does not match the ledger, see the audit report.
Audit flags: 4

Agreements:
  [ACTIVE] RE-001 — 12 Sunrise Close, Lekki (DEMO)
      Tenant: Adaeze Okafor (DEMO) | Landlord: Musa Abdullahi (DEMO)
      Rent ₦150,000/month x 12 months paid in | Released 5 month(s) | Held ₦1,050,000 | Released ₦750,000
      Next: Next release: ₦150,000 on 2026-07-01 (month 6 of 12; demo fee ₦1,500, landlord receives ₦148,500). ₦1,050,000 still held in escrow.
  [DISPUTE] RE-002 — 7 Palm Avenue, Ikeja (DEMO)
      Tenant: Funke Adeyemi (DEMO) | Landlord: Chidi Nwosu (DEMO)
      Rent ₦200,000/month x 12 months paid in | Released 4 month(s) | Held ₦1,600,000 | Released ₦800,000
      Next: Release on hold — dispute open since 2026-04-15 10:30. Resolve the dispute to resume the monthly releases or refund the tenant the remaining ₦1,600,000.
  [ACTIVE] RE-003 — 3 Mango Street, Surulere (DEMO)
      Tenant: Emeka Okonkwo (DEMO) | Landlord: Amina Bello (DEMO)
      Rent ₦120,000/month x 12 months paid in | Released 8 month(s) | Held ₦480,000 | Released ₦960,000
      Next: Next release: ₦120,000 on 2026-10-01 (month 9 of 12; demo fee ₦1,200, landlord receives ₦118,800). ₦480,000 still held in escrow.
  [COMPLETED] RE-004 — 21 River View Estate, Abuja (DEMO)
      Tenant: Tunde Balogun (DEMO) | Landlord: Ngozi Eze (DEMO)
      Rent ₦250,000/month x 12 months paid in | Released 13 month(s) | Held -₦250,000 | Released ₦3,250,000
      Next: Agreement complete — all 12 months released. Nothing further to release.
  [COMPLETED] RE-005 — 9 Harmony Close, Enugu (DEMO)
      Tenant: Ibrahim Sani (DEMO) | Landlord: Blessing Ude (DEMO)
      Rent ₦100,000/month x 6 months paid in | Released 2 month(s) | Held ₦0 | Released ₦200,000
      Next: Agreement closed early — the dispute was resolved in the tenant's favour and ₦400,000 was refunded. Nothing further to release.
  [ACTIVE] RE-006 — 15 Unity Road, Ibadan (DEMO)
      Tenant: Chiamaka Nwosu (DEMO) | Landlord: Yusuf Abdullahi (DEMO)
      Rent ₦180,000/month x 12 months paid in | Released 0 month(s) | Held ₦2,160,000 | Released ₦0
      Next: Next release: ₦180,000 on 2026-07-01 (month 1 of 12; demo fee ₦1,800, landlord receives ₦178,200). ₦2,160,000 still held in escrow.

RentEscrow — audit report (DEMO data)
================================================================
Checked 42 ledger entries across 6 agreements. Demo fee: 1% of each release.
Total deposited: ₦11,400,000 | Total released (gross): ₦5,960,000 | Total fees: ₦58,400 | Total refunded: ₦400,000

4 discrepancy flag(s):

  1. [RELEASE_WHILE_DISPUTED] (RE-002)
     RE-002 release RE-002-R4 of ₦200,000 was recorded on 2026-05-01 09:00, after the dispute raised on 2026-04-15 10:30 and before it was resolved (DEMO data) — a dispute freezes the next release, so this money should not have gone out.

  2. [FEE_MISMATCH] (RE-003)
     RE-003 release RE-003-R5 of ₦120,000 records a fee of ₦0, but the stated demo fee is 1% — ₦1,200 (DEMO data). The landlord was over- or under-charged by ₦1,200.

  3. [OVER_RELEASE] (RE-004)
     RE-004 released ₦3,250,000 but the tenant only deposited ₦3,000,000 into escrow (DEMO data) — ₦250,000 more went out than was ever paid in.

  4. [HELD_MISMATCH] (RE-005)
     RE-005 records ₦400,000 held in escrow, but the ledger shows ₦0 (deposit ₦600,000 minus releases ₦200,000 minus refunds ₦400,000) (DEMO data) — the recorded balance is ₦400,000 out.
```

All agreement names, tenant and landlord names, properties and
naira amounts in the examples are fictional DEMO data. No real
organisation or person is named.

## Project structure

```
rentescrow/
├── checker.py             # escrow, schedule, dispute flow and audit (all logic lives here)
├── cli.py                 # command-line interface
├── app.py                 # web UI (stdlib http.server, port 8024)
├── tests/
│   └── test_checker.py
├── requirements.txt       # empty — standard library only
├── LICENSE
└── README.md
```

## Tests

```bash
python -m unittest discover -s tests -v
```

56 tests, covering the DEMO data, per-agreement summaries, the
monthly release schedule, the full dispute flow (raise → frozen
release → resolve by release or refund, including the error cases),
every audit check (including a clean synthetic escrow that must
produce no flags), the escrow summary, and CLI smoke tests.

## What this cannot do

- **It handles no real money.** This is a local demo: it records
  figures and checks them, but it cannot collect, hold, send or
  pay out money. There is no bank, mobile-money or payment
  integration of any kind, and no real escrow account exists.
- **All data is fictional DEMO data.** The six agreements, their
  tenants, landlords, properties, the naira amounts and the
  discrepancies in the ledger were invented for this project so
  the escrow, dispute and audit logic can be demonstrated and
  tested. No real organisation or person is named anywhere in
  this project, and the flags are fictional examples — not
  findings about any real tenancy.
- **It has no live data source.** Nothing here is fetched from a
  bank, a property portal, a court or any other live system. The
  ledger is a fixed set of demo entries typed into the code.
- **It has no legal standing.** An audit report from this tool is
  a demonstration of what the checks would catch. It is not
  evidence, not an accounting record, not a tenancy agreement
  and not a substitute for a real escrow provider, a written
  tenancy agreement, or legal advice.
- **It cannot prove a real escrow is correct.** A clean audit here
  only means the entries that were typed in add up. If a payment
  happened off the books, or a deposit was never recorded at
  all, no ledger check can see it.
- **It cannot fix a discrepancy or enforce a dispute outcome.**
  It flags what is wrong and suggests what the two sides should
  agree on; the tenant, landlord and escrow holder themselves
  have to resolve it.
- **It stores nothing between runs.** The built-in DEMO data is
  fixed; the dispute-flow simulation in the interactive menu
  runs on a throwaway in-memory copy and is discarded when you
  quit. There is no database, no user accounts and no way to add
  a real agreement yet.

## Notes and limits

- A held balance is deposit minus releases minus refunds, exactly
  as the ledger adds up — so an extra release drives it negative
  (RE-004: -₦250,000), and the audit flag is what explains why.
  The summary does not silently "correct" the books; corrections
  belong in the ledger as new entries.
- The demo fee is 1% of each monthly release, deducted from the
  release before it reaches the landlord: the landlord receives
  rent minus fee. It is a stated demo fee, not a real charge.
- Everything runs locally. Nothing you enter is sent anywhere.

## License

MIT — see [LICENSE](LICENSE).
