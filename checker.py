"""RentEscrow — rent paid into escrow, released monthly (DEMO data).

Tenants in Nigeria often pay a full year of rent upfront — and then
the landlord disappears, or the house is not as promised and the
money is already gone. Landlords have the mirror problem: a tenant
moves in and never pays. This tool shows how an escrow arrangement
would work: the tenant pays the whole term into escrow, the escrow
releases one month's rent to the landlord each month (minus a small
demo fee), either side can raise a dispute that freezes the next
release, and a resolved dispute ends in the releases resuming or
the remaining money being refunded to the tenant. Every deposit,
release, dispute and refund is written to a transparent ledger
anyone can audit, and an audit report flags discrepancies — a
release made while a dispute was open, a fee that does not match
the stated rate, a held balance that does not add up, or more money
released than was ever deposited.

What it does NOT do: this is a local demo only. There is no real
money here, no bank or payment integration, no escrow account and
no legal standing. Every tenant, landlord, property and naira
figure in the built-in data is fictional and labelled DEMO. A clean
audit here proves nothing about a real tenancy, and a flagged
discrepancy here is a fictional example of what the check would
catch — not an accusation against any real person or organisation.

How the audit works (explained in full in ``audit_escrow``):
  * OVER_RELEASE — more rent released for an agreement than the
    tenant ever deposited into escrow.
  * RELEASE_WHILE_DISPUTED — a monthly release recorded after a
    dispute was raised and before it was resolved (a dispute
    freezes the next release, so no release should happen then).
  * FEE_MISMATCH — the fee recorded on a release is not the stated
    demo fee (1% of the release amount).
  * HELD_MISMATCH — the agreement's recorded held balance does
    not equal deposit minus releases minus refunds, as the ledger
    shows.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Escrow setup
# ---------------------------------------------------------------------------

FEE_RATE = 0.01  # demo fee: 1% of each monthly release, stated as a demo fee
CURRENCY = "NGN"


def fee_for(amount: int) -> int:
    """The demo fee on a release: 1% of the release amount."""
    return round(amount * FEE_RATE)


def format_naira(amount: int) -> str:
    """Format a naira amount, e.g. 150000 -> "₦150,000"."""
    sign = "-" if amount < 0 else ""
    return f"{sign}₦{abs(amount):,}"


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class Agreement:
    """One fictional rental agreement held in escrow (DEMO data)."""

    agreement_id: str  # e.g. "RE-001"
    property: str  # fictional property address, with "(DEMO)"
    tenant: str  # fictional tenant name, with "(DEMO)"
    landlord: str  # fictional landlord name, with "(DEMO)"
    monthly_rent: int  # naira per month (demo figure)
    term_months: int  # months paid into escrow upfront (demo figure)
    start_date: str  # tenancy start date (demo date)
    status: str  # "ACTIVE" / "DISPUTE" / "COMPLETED"
    held_recorded: int  # held balance as recorded on the agreement
    # (demo figure — the audit checks it against the ledger)
    next_release_date: str  # due date of the next monthly release,
    # or "" when no release is due (completed / refunded / on hold)


@dataclass
class LedgerEntry:
    """One timestamped entry in the escrow ledger (DEMO data)."""

    entry_id: str  # e.g. "RE-001-R3" — agreement RE-001, 3rd release
    agreement_id: str  # which agreement this entry belongs to
    timestamp: str  # when the entry was recorded (demo date/time)
    kind: str  # "deposit" / "release" / "dispute_raised" /
    # "dispute_resolved" / "refund"
    party: str  # who the entry concerns (tenant or landlord, DEMO)
    amount: int  # naira (demo figure)
    fee: int = 0  # demo fee charged on a release (0 for other kinds)
    month: int | None = None  # which tenancy month a release covers
    note: str = ""  # free-text note recorded with the entry


@dataclass
class ReleaseSlot:
    """One month in the monthly release schedule."""

    month: int  # tenancy month (1, 2, 3, ...)
    due_date: str  # scheduled release date (demo date)
    amount: int  # monthly rent released that month (demo naira)
    fee: int  # demo fee on that release (demo naira)
    status: str  # "RELEASED" / "SCHEDULED" / "HELD" / "REFUNDED"


@dataclass
class Dispute:
    """One dispute raised on an agreement (DEMO data)."""

    agreement_id: str
    raised_by: str  # tenant or landlord (DEMO name)
    raised_date: str  # demo date/time the dispute was raised
    reason: str  # what the dispute is about (demo text)
    status: str  # "OPEN" / "RESOLVED_RELEASE" / "RESOLVED_REFUND"
    resolved_date: str = ""  # demo date/time it was resolved, if any
    resolution: str = ""  # how it was resolved (demo text)


@dataclass
class Flag:
    """One discrepancy found by the audit."""

    flag_type: str  # OVER_RELEASE / RELEASE_WHILE_DISPUTED /
    # FEE_MISMATCH / HELD_MISMATCH
    agreement_id: str | None  # agreement involved, if any
    detail: str  # plain-language explanation of what is wrong


@dataclass
class AgreementSummary:
    """One agreement at a glance: what is held, released, and next."""

    agreement_id: str
    property: str
    tenant: str
    landlord: str
    monthly_rent: int
    term_months: int
    status: str
    deposited: int  # total paid into escrow (demo naira)
    released_gross: int  # total released to the landlord (demo naira)
    fees: int  # total demo fees charged on releases (demo naira)
    net_to_landlord: int  # released minus fees (demo naira)
    refunded: int  # total refunded to the tenant (demo naira)
    held: int  # still held in escrow, from the ledger (demo naira)
    held_recorded: int  # held balance as recorded on the agreement
    months_released: int  # tenancy months released so far
    months_remaining: int  # tenancy months still to release
    next_release_date: str
    next_action: str  # plain-language "what happens next"

    @property
    def months_paid_into_escrow(self) -> int:
        """Months the tenant paid for upfront (the term)."""
        return self.term_months


@dataclass
class EscrowSummary:
    """The whole escrow book at a glance."""

    agreement_count: int
    active_count: int
    dispute_count: int
    completed_count: int
    total_deposited: int  # deposits recorded, all agreements
    total_released_gross: int  # releases recorded, all agreements
    total_fees: int  # demo fees recorded, all agreements
    total_net_to_landlords: int  # released minus fees, all agreements
    total_refunded: int  # refunds recorded, all agreements
    total_held: int  # still held, from the ledger (all agreements)
    total_held_recorded: int  # held as recorded on the agreements
    flag_count: int


@dataclass
class AuditReport:
    """The full audit: every flag, plus the totals it was checked against."""

    flags: list[Flag] = field(default_factory=list)
    agreements_checked: int = 0
    entries_checked: int = 0
    total_deposited: int = 0
    total_released_gross: int = 0
    total_fees: int = 0
    total_refunded: int = 0

    @property
    def clean(self) -> bool:
        """True when the audit found no discrepancies at all."""
        return not self.flags

    def flags_of_type(self, flag_type: str) -> list[Flag]:
        return [f for f in self.flags if f.flag_type == flag_type]


# ---------------------------------------------------------------------------
# DEMO agreements, ledger and disputes (fictional data)
# ---------------------------------------------------------------------------
# *** DEMO DATA — fictional tenancies for demonstration only. ***
# No agreement here exists. The tenants, landlords, properties and
# naira amounts were invented, and the discrepancies in the ledger
# were planted on purpose so the audit has something to catch. No
# real organisation or person is named here, and no real money is
# involved.
#
# The story in the data (all fictional):
#   * RE-001: a clean, active tenancy — 5 of 12 months released,
#     the rest still held, next release due 2026-07-01.
#   * RE-002: the tenant raised a dispute on 2026-04-15 (leaking
#     roof, landlord not repairing), but a 4th monthly release
#     still went out on 2026-05-01 while the dispute was open.
#   * RE-003: 8 of 12 months released, but the month 5 release
#     records a fee of ₦0 instead of the 1% demo fee (₦1,200).
#   * RE-004: the 12-month term finished, but a 13th release went
#     out — more rent released than the tenant ever deposited.
#   * RE-005: a dispute resolved in the tenant's favour — the
#     remaining ₦400,000 was refunded — but the agreement still
#     records ₦400,000 as held, so the recorded balance is stale.
#   * RE-006: a new tenancy, deposit just paid in, no release yet.

DEMO_AGREEMENTS: list[Agreement] = [
    Agreement("RE-001", "12 Sunrise Close, Lekki (DEMO)",
              "Adaeze Okafor (DEMO)", "Musa Abdullahi (DEMO)",
              150_000, 12, "2026-01-01", "ACTIVE", 1_050_000,
              "2026-07-01"),
    Agreement("RE-002", "7 Palm Avenue, Ikeja (DEMO)",
              "Funke Adeyemi (DEMO)", "Chidi Nwosu (DEMO)",
              200_000, 12, "2026-01-01", "DISPUTE", 1_600_000, ""),
    Agreement("RE-003", "3 Mango Street, Surulere (DEMO)",
              "Emeka Okonkwo (DEMO)", "Amina Bello (DEMO)",
              120_000, 12, "2026-01-01", "ACTIVE", 480_000,
              "2026-10-01"),
    Agreement("RE-004", "21 River View Estate, Abuja (DEMO)",
              "Tunde Balogun (DEMO)", "Ngozi Eze (DEMO)",
              250_000, 12, "2026-01-01", "COMPLETED", -250_000, ""),
    Agreement("RE-005", "9 Harmony Close, Enugu (DEMO)",
              "Ibrahim Sani (DEMO)", "Blessing Ude (DEMO)",
              100_000, 6, "2026-02-01", "COMPLETED", 400_000, ""),
    Agreement("RE-006", "15 Unity Road, Ibadan (DEMO)",
              "Chiamaka Nwosu (DEMO)", "Yusuf Abdullahi (DEMO)",
              180_000, 12, "2026-06-01", "ACTIVE", 2_160_000,
              "2026-07-01"),
]

DEMO_DISPUTES: list[Dispute] = [
    Dispute("RE-002", "Funke Adeyemi (DEMO)", "2026-04-15 10:30",
            "Leaking roof in the bedroom; landlord has not repaired "
            "it after three requests (DEMO)",
            "OPEN"),
    Dispute("RE-005", "Ibrahim Sani (DEMO)", "2026-04-20 09:15",
            "Landlord refused to fix the broken water pump; tenant "
            "vacated early (DEMO)",
            "RESOLVED_REFUND", "2026-05-10 14:00",
            "Resolved in the tenant's favour: remaining escrow "
            "refunded to the tenant (DEMO)"),
]

# Ledger entries, in order. Deposit entries are dated at the start of
# each tenancy; releases on the 1st of each month; dispute entries on
# the day the dispute was raised or resolved. Amounts are DEMO figures.
DEMO_LEDGER: list[LedgerEntry] = [
    # --- RE-001: deposit + 5 monthly releases ---
    LedgerEntry("RE-001-D1", "RE-001", "2026-01-01 09:00", "deposit",
                "Adaeze Okafor (DEMO)", 1_800_000,
                note="12 months x ₦150,000 paid into escrow"),
    LedgerEntry("RE-001-R1", "RE-001", "2026-02-01 09:00", "release",
                "Musa Abdullahi (DEMO)", 150_000, 1_500, 1,
                "Month 1 release to landlord"),
    LedgerEntry("RE-001-R2", "RE-001", "2026-03-01 09:00", "release",
                "Musa Abdullahi (DEMO)", 150_000, 1_500, 2,
                "Month 2 release to landlord"),
    LedgerEntry("RE-001-R3", "RE-001", "2026-04-01 09:00", "release",
                "Musa Abdullahi (DEMO)", 150_000, 1_500, 3,
                "Month 3 release to landlord"),
    LedgerEntry("RE-001-R4", "RE-001", "2026-05-01 09:00", "release",
                "Musa Abdullahi (DEMO)", 150_000, 1_500, 4,
                "Month 4 release to landlord"),
    LedgerEntry("RE-001-R5", "RE-001", "2026-06-01 09:00", "release",
                "Musa Abdullahi (DEMO)", 150_000, 1_500, 5,
                "Month 5 release to landlord"),
    # --- RE-002: deposit + 3 releases, dispute, then a release
    #     recorded while the dispute was open (DEMO discrepancy) ---
    LedgerEntry("RE-002-D1", "RE-002", "2026-01-08 09:00", "deposit",
                "Funke Adeyemi (DEMO)", 2_400_000,
                note="12 months x ₦200,000 paid into escrow"),
    LedgerEntry("RE-002-R1", "RE-002", "2026-02-01 09:00", "release",
                "Chidi Nwosu (DEMO)", 200_000, 2_000, 1,
                "Month 1 release to landlord"),
    LedgerEntry("RE-002-R2", "RE-002", "2026-03-01 09:00", "release",
                "Chidi Nwosu (DEMO)", 200_000, 2_000, 2,
                "Month 2 release to landlord"),
    LedgerEntry("RE-002-R3", "RE-002", "2026-04-01 09:00", "release",
                "Chidi Nwosu (DEMO)", 200_000, 2_000, 3,
                "Month 3 release to landlord"),
    LedgerEntry("RE-002-X1", "RE-002", "2026-04-15 10:30",
                "dispute_raised", "Funke Adeyemi (DEMO)", 0,
                note="Dispute raised: leaking roof, landlord has not "
                     "repaired it (DEMO)"),
    # DEMO discrepancy: a release went out while the dispute was open.
    LedgerEntry("RE-002-R4", "RE-002", "2026-05-01 09:00", "release",
                "Chidi Nwosu (DEMO)", 200_000, 2_000, 4,
                "Month 4 release to landlord — recorded while the "
                "dispute was open (DEMO)"),
    # --- RE-003: deposit + 8 releases, one with the wrong fee ---
    LedgerEntry("RE-003-D1", "RE-003", "2026-01-10 09:00", "deposit",
                "Emeka Okonkwo (DEMO)", 1_440_000,
                note="12 months x ₦120,000 paid into escrow"),
    LedgerEntry("RE-003-R1", "RE-003", "2026-02-01 09:00", "release",
                "Amina Bello (DEMO)", 120_000, 1_200, 1,
                "Month 1 release to landlord"),
    LedgerEntry("RE-003-R2", "RE-003", "2026-03-01 09:00", "release",
                "Amina Bello (DEMO)", 120_000, 1_200, 2,
                "Month 2 release to landlord"),
    LedgerEntry("RE-003-R3", "RE-003", "2026-04-01 09:00", "release",
                "Amina Bello (DEMO)", 120_000, 1_200, 3,
                "Month 3 release to landlord"),
    LedgerEntry("RE-003-R4", "RE-003", "2026-05-01 09:00", "release",
                "Amina Bello (DEMO)", 120_000, 1_200, 4,
                "Month 4 release to landlord"),
    # DEMO discrepancy: month 5 fee recorded as ₦0, not the 1% fee.
    LedgerEntry("RE-003-R5", "RE-003", "2026-06-01 09:00", "release",
                "Amina Bello (DEMO)", 120_000, 0, 5,
                "Month 5 release to landlord — fee recorded as ₦0 "
                "instead of the 1% demo fee (DEMO)"),
    LedgerEntry("RE-003-R6", "RE-003", "2026-07-01 09:00", "release",
                "Amina Bello (DEMO)", 120_000, 1_200, 6,
                "Month 6 release to landlord"),
    LedgerEntry("RE-003-R7", "RE-003", "2026-08-01 09:00", "release",
                "Amina Bello (DEMO)", 120_000, 1_200, 7,
                "Month 7 release to landlord"),
    LedgerEntry("RE-003-R8", "RE-003", "2026-09-01 09:00", "release",
                "Amina Bello (DEMO)", 120_000, 1_200, 8,
                "Month 8 release to landlord"),
    # --- RE-004: deposit + 12 releases + a 13th release (DEMO
    #     discrepancy: more released than was ever deposited) ---
    LedgerEntry("RE-004-D1", "RE-004", "2026-01-03 09:00", "deposit",
                "Tunde Balogun (DEMO)", 3_000_000,
                note="12 months x ₦250,000 paid into escrow"),
    LedgerEntry("RE-004-R1", "RE-004", "2026-02-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 1,
                "Month 1 release to landlord"),
    LedgerEntry("RE-004-R2", "RE-004", "2026-03-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 2,
                "Month 2 release to landlord"),
    LedgerEntry("RE-004-R3", "RE-004", "2026-04-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 3,
                "Month 3 release to landlord"),
    LedgerEntry("RE-004-R4", "RE-004", "2026-05-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 4,
                "Month 4 release to landlord"),
    LedgerEntry("RE-004-R5", "RE-004", "2026-06-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 5,
                "Month 5 release to landlord"),
    LedgerEntry("RE-004-R6", "RE-004", "2026-07-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 6,
                "Month 6 release to landlord"),
    LedgerEntry("RE-004-R7", "RE-004", "2026-08-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 7,
                "Month 7 release to landlord"),
    LedgerEntry("RE-004-R8", "RE-004", "2026-09-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 8,
                "Month 8 release to landlord"),
    LedgerEntry("RE-004-R9", "RE-004", "2026-10-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 9,
                "Month 9 release to landlord"),
    LedgerEntry("RE-004-R10", "RE-004", "2026-11-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 10,
                "Month 10 release to landlord"),
    LedgerEntry("RE-004-R11", "RE-004", "2026-12-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 11,
                "Month 11 release to landlord"),
    LedgerEntry("RE-004-R12", "RE-004", "2027-01-01 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 12,
                "Month 12 release to landlord — term complete"),
    LedgerEntry("RE-004-R13", "RE-004", "2027-01-15 09:00", "release",
                "Ngozi Eze (DEMO)", 250_000, 2_500, 13,
                "Extra release after the 12-month term ended (DEMO)"),
    # --- RE-005: deposit + 2 releases, dispute, resolved in the
    #     tenant's favour, remaining escrow refunded ---
    LedgerEntry("RE-005-D1", "RE-005", "2026-02-01 09:00", "deposit",
                "Ibrahim Sani (DEMO)", 600_000,
                note="6 months x ₦100,000 paid into escrow"),
    LedgerEntry("RE-005-R1", "RE-005", "2026-03-01 09:00", "release",
                "Blessing Ude (DEMO)", 100_000, 1_000, 1,
                "Month 1 release to landlord"),
    LedgerEntry("RE-005-R2", "RE-005", "2026-04-01 09:00", "release",
                "Blessing Ude (DEMO)", 100_000, 1_000, 2,
                "Month 2 release to landlord"),
    LedgerEntry("RE-005-X1", "RE-005", "2026-04-20 09:15",
                "dispute_raised", "Ibrahim Sani (DEMO)", 0,
                note="Dispute raised: broken water pump, tenant "
                     "vacated early (DEMO)"),
    LedgerEntry("RE-005-X2", "RE-005", "2026-05-10 14:00",
                "dispute_resolved", "Ibrahim Sani (DEMO)", 0,
                note="Dispute resolved in the tenant's favour (DEMO)"),
    LedgerEntry("RE-005-F1", "RE-005", "2026-05-10 14:05", "refund",
                "Ibrahim Sani (DEMO)", 400_000,
                note="Remaining escrow refunded to the tenant"),
    # --- RE-006: deposit only, no release yet ---
    LedgerEntry("RE-006-D1", "RE-006", "2026-05-20 09:00", "deposit",
                "Chiamaka Nwosu (DEMO)", 2_160_000,
                note="12 months x ₦180,000 paid into escrow"),
]


def fresh_demo_state():
    """Deep copies of the DEMO data, for simulations that mutate it.

    The built-in DEMO data itself is never changed; callers that want
    to try the dispute flow (raise, resolve, release) work on the
    copies returned here.
    """
    return (copy.deepcopy(DEMO_AGREEMENTS),
            copy.deepcopy(DEMO_LEDGER),
            copy.deepcopy(DEMO_DISPUTES))


def agreement_ids() -> list[str]:
    """IDs of all DEMO agreements, in order."""
    return [a.agreement_id for a in DEMO_AGREEMENTS]


def find_agreement(agreement_id: str,
                   agreements: list[Agreement] | None = None
                   ) -> Agreement:
    """Find an agreement by ID.

    Matching is case-insensitive and ignores surrounding space, so
    "re-001" finds "RE-001". Raises ValueError for an unknown ID.
    """
    group = DEMO_AGREEMENTS if agreements is None else agreements
    cleaned = str(agreement_id or "").strip().upper()
    for agreement in group:
        if agreement.agreement_id.upper() == cleaned:
            return agreement
    raise ValueError(
        f"Unknown agreement: {agreement_id!r}. Agreements in this "
        f"DEMO escrow are: " + ", ".join(a.agreement_id for a in group)
        + "."
    )


# ---------------------------------------------------------------------------
# Ledger queries
# ---------------------------------------------------------------------------


def entries_for_agreement(agreement_id: str,
                          entries: list[LedgerEntry] | None = None,
                          agreements: list[Agreement] | None = None
                          ) -> list[LedgerEntry]:
    """Ledger entries for one agreement, in entry order."""
    ledger = DEMO_LEDGER if entries is None else entries
    agreement = find_agreement(agreement_id, agreements)
    return [e for e in ledger if e.agreement_id == agreement.agreement_id]


def total_deposited(agreement_id: str,
                    entries: list[LedgerEntry] | None = None,
                    agreements: list[Agreement] | None = None) -> int:
    """Naira the tenant paid into escrow for one agreement."""
    return sum(e.amount for e in entries_for_agreement(
        agreement_id, entries, agreements) if e.kind == "deposit")


def total_released_gross(agreement_id: str,
                         entries: list[LedgerEntry] | None = None,
                         agreements: list[Agreement] | None = None) -> int:
    """Naira released to the landlord for one agreement (before fees)."""
    return sum(e.amount for e in entries_for_agreement(
        agreement_id, entries, agreements) if e.kind == "release")


def total_fees_recorded(agreement_id: str,
                        entries: list[LedgerEntry] | None = None,
                        agreements: list[Agreement] | None = None) -> int:
    """Demo fees recorded on releases for one agreement."""
    return sum(e.fee for e in entries_for_agreement(
        agreement_id, entries, agreements) if e.kind == "release")


def total_refunded(agreement_id: str,
                   entries: list[LedgerEntry] | None = None,
                   agreements: list[Agreement] | None = None) -> int:
    """Naira refunded to the tenant for one agreement."""
    return sum(e.amount for e in entries_for_agreement(
        agreement_id, entries, agreements) if e.kind == "refund")


def months_released(agreement_id: str,
                    entries: list[LedgerEntry] | None = None,
                    agreements: list[Agreement] | None = None) -> int:
    """How many tenancy months have been released for one agreement."""
    return len([e for e in entries_for_agreement(
        agreement_id, entries, agreements) if e.kind == "release"])


def held_in_escrow(agreement_id: str,
                   entries: list[LedgerEntry] | None = None,
                   agreements: list[Agreement] | None = None) -> int:
    """Naira still held in escrow for one agreement, from the ledger.

    Deposit minus releases minus refunds. A negative figure means
    more went out than was ever deposited — which the audit flags.
    """
    return (total_deposited(agreement_id, entries, agreements)
            - total_released_gross(agreement_id, entries, agreements)
            - total_refunded(agreement_id, entries, agreements))


def disputes_for_agreement(agreement_id: str,
                           disputes: list[Dispute] | None = None,
                           agreements: list[Agreement] | None = None
                           ) -> list[Dispute]:
    """Disputes raised on one agreement, in raised order."""
    group = DEMO_DISPUTES if disputes is None else disputes
    agreement = find_agreement(agreement_id, agreements)
    return [d for d in group
            if d.agreement_id == agreement.agreement_id]


def open_dispute(agreement_id: str,
                 disputes: list[Dispute] | None = None,
                 agreements: list[Agreement] | None = None
                 ) -> Dispute | None:
    """The open dispute on an agreement, or None if there is none."""
    for dispute in disputes_for_agreement(agreement_id, disputes,
                                         agreements):
        if dispute.status == "OPEN":
            return dispute
    return None


# ---------------------------------------------------------------------------
# Agreement summary and release schedule
# ---------------------------------------------------------------------------


def next_action_for(agreement: Agreement,
                    entries: list[LedgerEntry] | None = None,
                    agreements: list[Agreement] | None = None,
                    disputes: list[Dispute] | None = None) -> str:
    """Plain-language "what happens next" for one agreement."""
    released = months_released(agreement.agreement_id, entries, agreements)
    if agreement.status == "DISPUTE":
        dispute = open_dispute(agreement.agreement_id, disputes, agreements)
        since = dispute.raised_date if dispute else "unknown date"
        return (
            f"Release on hold — dispute open since {since}. Resolve "
            f"the dispute to resume the monthly releases or refund "
            f"the tenant the remaining "
            f"{format_naira(held_in_escrow(agreement.agreement_id, entries, agreements))}."
        )
    if agreement.status == "COMPLETED":
        refunded = total_refunded(agreement.agreement_id, entries,
                                  agreements)
        if refunded:
            return (
                f"Agreement closed early — the dispute was resolved "
                f"in the tenant's favour and "
                f"{format_naira(refunded)} was refunded. Nothing "
                f"further to release."
            )
        return ("Agreement complete — all "
                f"{agreement.term_months} months released. Nothing "
                f"further to release.")
    due = agreement.next_release_date or "no date set"
    net = agreement.monthly_rent - fee_for(agreement.monthly_rent)
    return (
        f"Next release: {format_naira(agreement.monthly_rent)} on "
        f"{due} (month {released + 1} of {agreement.term_months}; "
        f"demo fee {format_naira(fee_for(agreement.monthly_rent))}, "
        f"landlord receives {format_naira(net)}). "
        f"{format_naira(held_in_escrow(agreement.agreement_id, entries, agreements))} "
        f"still held in escrow."
    )


def agreement_summary(agreement_id: str,
                      agreements: list[Agreement] | None = None,
                      entries: list[LedgerEntry] | None = None,
                      disputes: list[Dispute] | None = None
                      ) -> AgreementSummary:
    """One agreement at a glance: held, released, and what happens next."""
    agreement = find_agreement(agreement_id, agreements)
    ledger = DEMO_LEDGER if entries is None else entries
    deposited = total_deposited(agreement.agreement_id, ledger, agreements)
    released = total_released_gross(agreement.agreement_id, ledger,
                                    agreements)
    fees = total_fees_recorded(agreement.agreement_id, ledger, agreements)
    refunded = total_refunded(agreement.agreement_id, ledger, agreements)
    held = held_in_escrow(agreement.agreement_id, ledger, agreements)
    months_out = months_released(agreement.agreement_id, ledger, agreements)
    return AgreementSummary(
        agreement_id=agreement.agreement_id,
        property=agreement.property,
        tenant=agreement.tenant,
        landlord=agreement.landlord,
        monthly_rent=agreement.monthly_rent,
        term_months=agreement.term_months,
        status=agreement.status,
        deposited=deposited,
        released_gross=released,
        fees=fees,
        net_to_landlord=released - fees,
        refunded=refunded,
        held=held,
        held_recorded=agreement.held_recorded,
        months_released=months_out,
        months_remaining=max(0, agreement.term_months - months_out),
        next_release_date=agreement.next_release_date,
        next_action=next_action_for(agreement, ledger, agreements,
                                    disputes),
    )


def release_schedule(agreement_id: str,
                     agreements: list[Agreement] | None = None,
                     entries: list[LedgerEntry] | None = None,
                     disputes: list[Dispute] | None = None
                     ) -> list[ReleaseSlot]:
    """The monthly release schedule for one agreement.

    One slot per tenancy month. A month is RELEASED when the ledger
    has a release entry for it, REFUNDED when the agreement was
    closed by a refund, HELD when the agreement is in dispute, and
    SCHEDULED otherwise. Due dates step monthly from the tenancy
    start date (the first release falls one month after the start).
    """
    agreement = find_agreement(agreement_id, agreements)
    ledger = DEMO_LEDGER if entries is None else entries
    released_months = {e.month for e in entries_for_agreement(
        agreement.agreement_id, ledger, agreements)
        if e.kind == "release"}
    refunded = total_refunded(agreement.agreement_id, ledger,
                              agreements) > 0
    start_year, start_month = (int(part) for part in
                               agreement.start_date.split("-")[:2])
    slots: list[ReleaseSlot] = []
    for month in range(1, agreement.term_months + 1):
        year = start_year + (start_month + month - 1) // 12
        due_month = (start_month + month - 1) % 12 + 1
        due_date = f"{year:04d}-{due_month:02d}-01"
        if month in released_months:
            status = "RELEASED"
        elif refunded:
            status = "REFUNDED"
        elif agreement.status == "DISPUTE":
            status = "HELD"
        else:
            status = "SCHEDULED"
        slots.append(ReleaseSlot(
            month=month,
            due_date=due_date,
            amount=agreement.monthly_rent,
            fee=fee_for(agreement.monthly_rent),
            status=status,
        ))
    return slots


# ---------------------------------------------------------------------------
# Dispute flow (operates on copies from fresh_demo_state)
# ---------------------------------------------------------------------------


def raise_dispute(agreements: list[Agreement],
                  entries: list[LedgerEntry],
                  disputes: list[Dispute],
                  agreement_id: str,
                  raised_by: str,
                  reason: str,
                  raised_date: str = "2026-12-28 12:00") -> Dispute:
    """Raise a dispute on an agreement: the next release is frozen.

    Sets the agreement status to DISPUTE, records the dispute and a
    ledger entry. Raises ValueError if the agreement is already in
    dispute or is already completed.
    """
    agreement = find_agreement(agreement_id, agreements)
    if agreement.status == "DISPUTE":
        raise ValueError(
            f"{agreement.agreement_id} is already in dispute — "
            f"resolve the open dispute first (DEMO simulation)."
        )
    if agreement.status == "COMPLETED":
        raise ValueError(
            f"{agreement.agreement_id} is already completed — a "
            f"dispute cannot be raised on it (DEMO simulation)."
        )
    dispute = Dispute(
        agreement_id=agreement.agreement_id,
        raised_by=raised_by,
        raised_date=raised_date,
        reason=reason,
        status="OPEN",
    )
    disputes.append(dispute)
    entries.append(LedgerEntry(
        entry_id=f"{agreement.agreement_id}-X{len(disputes)}",
        agreement_id=agreement.agreement_id,
        timestamp=raised_date,
        kind="dispute_raised",
        party=raised_by,
        amount=0,
        note=f"Dispute raised: {reason}",
    ))
    agreement.status = "DISPUTE"
    agreement.next_release_date = ""
    return dispute


def resolve_dispute(agreements: list[Agreement],
                    entries: list[LedgerEntry],
                    disputes: list[Dispute],
                    agreement_id: str,
                    outcome: str,
                    resolved_date: str = "2026-12-28 15:00"
                    ) -> Dispute:
    """Resolve an open dispute — release or refund.

    ``outcome`` is "release" (releases resume: the agreement goes
    back to ACTIVE and the next release is due) or "refund" (the
    remaining escrow is refunded to the tenant and the agreement
    closes as COMPLETED). Raises ValueError for an unknown outcome
    or when there is no open dispute on the agreement.
    """
    agreement = find_agreement(agreement_id, agreements)
    dispute = open_dispute(agreement_id, disputes, agreements)
    if dispute is None:
        raise ValueError(
            f"{agreement.agreement_id} has no open dispute to "
            f"resolve (DEMO simulation)."
        )
    if outcome not in ("release", "refund"):
        raise ValueError(
            f"Unknown dispute outcome: {outcome!r}. Use 'release' "
            f"(resume releases) or 'refund' (refund the tenant)."
        )
    dispute.resolved_date = resolved_date
    if outcome == "release":
        dispute.status = "RESOLVED_RELEASE"
        dispute.resolution = (
            "Resolved in the landlord's favour: monthly releases "
            "resume (DEMO simulation)"
        )
        agreement.status = "ACTIVE"
        agreement.next_release_date = resolved_date.split(" ")[0]
    else:
        held = held_in_escrow(agreement.agreement_id, entries, agreements)
        dispute.status = "RESOLVED_REFUND"
        dispute.resolution = (
            "Resolved in the tenant's favour: remaining escrow "
            "refunded to the tenant (DEMO simulation)"
        )
        agreement.status = "COMPLETED"
        agreement.next_release_date = ""
        agreement.held_recorded = 0
        entries.append(LedgerEntry(
            entry_id=f"{agreement.agreement_id}-F1",
            agreement_id=agreement.agreement_id,
            timestamp=resolved_date,
            kind="refund",
            party=agreement.tenant,
            amount=held,
            note="Remaining escrow refunded to the tenant",
        ))
    entries.append(LedgerEntry(
        entry_id=f"{agreement.agreement_id}-X{len(disputes) + 1}",
        agreement_id=agreement.agreement_id,
        timestamp=resolved_date,
        kind="dispute_resolved",
        party=dispute.raised_by,
        amount=0,
        note=dispute.resolution,
    ))
    return dispute


def release_next_month(agreements: list[Agreement],
                       entries: list[LedgerEntry],
                       agreement_id: str,
                       release_date: str = "2026-12-28 09:00"
                       ) -> LedgerEntry:
    """Release the next month's rent to the landlord (minus the fee).

    Raises ValueError when the agreement is in dispute (releases are
    frozen), when it is completed, or when the whole term has
    already been released. Marks the agreement COMPLETED when the
    last month is released.
    """
    agreement = find_agreement(agreement_id, agreements)
    if agreement.status == "DISPUTE":
        raise ValueError(
            f"{agreement.agreement_id} is in dispute — the next "
            f"release is frozen until the dispute is resolved "
            f"(DEMO simulation)."
        )
    if agreement.status == "COMPLETED":
        raise ValueError(
            f"{agreement.agreement_id} is already completed — "
            f"there is nothing left to release (DEMO simulation)."
        )
    released = months_released(agreement.agreement_id, entries, agreements)
    if released >= agreement.term_months:
        raise ValueError(
            f"{agreement.agreement_id} has already released all "
            f"{agreement.term_months} months (DEMO simulation)."
        )
    month = released + 1
    entry = LedgerEntry(
        entry_id=f"{agreement.agreement_id}-R{month}",
        agreement_id=agreement.agreement_id,
        timestamp=release_date,
        kind="release",
        party=agreement.landlord,
        amount=agreement.monthly_rent,
        fee=fee_for(agreement.monthly_rent),
        month=month,
        note=f"Month {month} release to landlord",
    )
    entries.append(entry)
    agreement.held_recorded = held_in_escrow(agreement.agreement_id,
                                             entries, agreements)
    if month == agreement.term_months:
        agreement.status = "COMPLETED"
        agreement.next_release_date = ""
    else:
        year, due_month = (int(part) for part in
                           agreement.start_date.split("-")[:2])
        total = due_month + month + 1
        agreement.next_release_date = (
            f"{year + (total - 1) // 12:04d}-{(total - 1) % 12 + 1:02d}-01"
        )
    return entry


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


def audit_escrow(agreements: list[Agreement] | None = None,
                 entries: list[LedgerEntry] | None = None,
                 disputes: list[Dispute] | None = None) -> AuditReport:
    """Audit the escrow ledger and flag every discrepancy found.

    Four checks, each explained in the flag it produces:
      * OVER_RELEASE — the releases for an agreement add up to more
        than the tenant deposited into escrow.
      * RELEASE_WHILE_DISPUTED — a release entry timestamped after
        a dispute was raised and before it was resolved (or while
        it is still open). A dispute freezes the next release.
      * FEE_MISMATCH — the fee recorded on a release is not the
        stated demo fee (1% of the release amount).
      * HELD_MISMATCH — the agreement's recorded held balance does
        not equal deposit minus releases minus refunds, as the
        ledger shows.

    The arguments default to the DEMO data, so the checks can also
    be run on caller-supplied data (the tests do this with a clean
    escrow).
    """
    group = DEMO_AGREEMENTS if agreements is None else agreements
    ledger = DEMO_LEDGER if entries is None else entries
    group_disputes = DEMO_DISPUTES if disputes is None else disputes
    flags: list[Flag] = []

    # 1. Over-release: releases must never exceed the deposit.
    for agreement in group:
        deposited = total_deposited(agreement.agreement_id, ledger, group)
        released = total_released_gross(agreement.agreement_id, ledger, group)
        if released > deposited:
            flags.append(Flag(
                flag_type="OVER_RELEASE",
                agreement_id=agreement.agreement_id,
                detail=(
                    f"{agreement.agreement_id} released "
                    f"{format_naira(released)} but the tenant only "
                    f"deposited {format_naira(deposited)} into "
                    f"escrow (DEMO data) — "
                    f"{format_naira(released - deposited)} more "
                    f"went out than was ever paid in."
                ),
            ))

    # 2. Release while disputed: no release between a dispute being
    #    raised and it being resolved (or while it is still open).
    for dispute in group_disputes:
        raised = dispute.raised_date
        resolved = dispute.resolved_date or "9999-12-31 23:59"
        for entry in ledger:
            if (entry.agreement_id == dispute.agreement_id
                    and entry.kind == "release"
                    and raised < entry.timestamp < resolved):
                flags.append(Flag(
                    flag_type="RELEASE_WHILE_DISPUTED",
                    agreement_id=dispute.agreement_id,
                    detail=(
                        f"{dispute.agreement_id} release "
                        f"{entry.entry_id} of "
                        f"{format_naira(entry.amount)} was recorded "
                        f"on {entry.timestamp}, after the dispute "
                        f"raised on {raised} and before it was "
                        f"resolved (DEMO data) — a dispute freezes "
                        f"the next release, so this money should "
                        f"not have gone out."
                    ),
                ))

    # 3. Fee mismatch: the fee on a release must be the 1% demo fee.
    for entry in ledger:
        if entry.kind == "release" and entry.fee != fee_for(entry.amount):
            flags.append(Flag(
                flag_type="FEE_MISMATCH",
                agreement_id=entry.agreement_id,
                detail=(
                    f"{entry.agreement_id} release {entry.entry_id} "
                    f"of {format_naira(entry.amount)} records a fee "
                    f"of {format_naira(entry.fee)}, but the stated "
                    f"demo fee is 1% — "
                    f"{format_naira(fee_for(entry.amount))} (DEMO "
                    f"data). The landlord was over- or under-charged "
                    f"by {format_naira(abs(entry.fee - fee_for(entry.amount)))}."
                ),
            ))

    # 4. Held mismatch: recorded held must equal deposit - releases
    #    - refunds, as the ledger shows.
    for agreement in group:
        held = held_in_escrow(agreement.agreement_id, ledger, group)
        if agreement.held_recorded != held:
            flags.append(Flag(
                flag_type="HELD_MISMATCH",
                agreement_id=agreement.agreement_id,
                detail=(
                    f"{agreement.agreement_id} records "
                    f"{format_naira(agreement.held_recorded)} held "
                    f"in escrow, but the ledger shows "
                    f"{format_naira(held)} (deposit "
                    f"{format_naira(total_deposited(agreement.agreement_id, ledger, group))} "
                    f"minus releases "
                    f"{format_naira(total_released_gross(agreement.agreement_id, ledger, group))} "
                    f"minus refunds "
                    f"{format_naira(total_refunded(agreement.agreement_id, ledger, group))}) "
                    f"(DEMO data) — the recorded balance is "
                    f"{format_naira(abs(agreement.held_recorded - held))} out."
                ),
            ))

    flags.sort(key=lambda f: (f.agreement_id or "", f.flag_type))
    return AuditReport(
        flags=flags,
        agreements_checked=len(group),
        entries_checked=len(ledger),
        total_deposited=sum(e.amount for e in ledger
                            if e.kind == "deposit"),
        total_released_gross=sum(e.amount for e in ledger
                                 if e.kind == "release"),
        total_fees=sum(e.fee for e in ledger if e.kind == "release"),
        total_refunded=sum(e.amount for e in ledger
                           if e.kind == "refund"),
    )


# ---------------------------------------------------------------------------
# Escrow summary
# ---------------------------------------------------------------------------


def escrow_summary(agreements: list[Agreement] | None = None,
                   entries: list[LedgerEntry] | None = None
                   ) -> EscrowSummary:
    """The whole DEMO escrow book at a glance, with audit totals."""
    group = DEMO_AGREEMENTS if agreements is None else agreements
    ledger = DEMO_LEDGER if entries is None else entries
    report = audit_escrow(group, ledger)
    summaries = [agreement_summary(a.agreement_id, group, ledger)
                 for a in group]
    return EscrowSummary(
        agreement_count=len(group),
        active_count=sum(1 for a in group if a.status == "ACTIVE"),
        dispute_count=sum(1 for a in group if a.status == "DISPUTE"),
        completed_count=sum(1 for a in group if a.status == "COMPLETED"),
        total_deposited=report.total_deposited,
        total_released_gross=report.total_released_gross,
        total_fees=report.total_fees,
        total_net_to_landlords=report.total_released_gross
        - report.total_fees,
        total_refunded=report.total_refunded,
        total_held=sum(s.held for s in summaries),
        total_held_recorded=sum(s.held_recorded for s in summaries),
        flag_count=len(report.flags),
    )
