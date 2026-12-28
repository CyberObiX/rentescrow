"""Command-line interface for RentEscrow.

Usage:
    python cli.py --example
    python cli.py --summary
    python cli.py --agreement RE-001
    python cli.py --schedule RE-001
    python cli.py --ledger
    python cli.py --disputes
    python cli.py --audit
    python cli.py --interactive
    python cli.py --example --json

Run without arguments to be prompted interactively.

All agreement data is fictional DEMO data. This tool is a local
demo only: no real money, no bank integration, no escrow account,
no legal standing. The demo fee is 1% of each monthly release.
"""

from __future__ import annotations

import argparse
import json
import sys

from checker import (
    DEMO_DISPUTES,
    DEMO_LEDGER,
    FEE_RATE,
    agreement_ids,
    agreement_summary,
    audit_escrow,
    disputes_for_agreement,
    entries_for_agreement,
    escrow_summary,
    format_naira,
    fresh_demo_state,
    raise_dispute,
    release_next_month,
    release_schedule,
    resolve_dispute,
)


def _print_summary() -> None:
    summary = escrow_summary()
    print("\nRentEscrow — escrow book summary (DEMO data)")
    print("=" * 64)
    print(f"Agreements: {summary.agreement_count} | ACTIVE: "
          f"{summary.active_count} | In dispute: {summary.dispute_count} "
          f"| COMPLETED: {summary.completed_count}")
    print(f"Demo fee: {FEE_RATE:.0%} of each monthly release")
    print(f"Total deposited into escrow: "
          f"{format_naira(summary.total_deposited)}")
    print(f"Total released to landlords (gross): "
          f"{format_naira(summary.total_released_gross)}")
    print(f"Total demo fees charged: {format_naira(summary.total_fees)}")
    print(f"Total received by landlords (net): "
          f"{format_naira(summary.total_net_to_landlords)}")
    print(f"Total refunded to tenants: "
          f"{format_naira(summary.total_refunded)}")
    print(f"Total still held in escrow (ledger): "
          f"{format_naira(summary.total_held)}")
    if summary.total_held_recorded != summary.total_held:
        print(f"Total held as recorded on the agreements: "
              f"{format_naira(summary.total_held_recorded)} — "
              f"does not match the ledger, see the audit report.")
    print(f"Audit flags: {summary.flag_count}")
    print("\nAgreements:")
    for agreement_id in agreement_ids():
        detail = agreement_summary(agreement_id)
        print(f"  [{detail.status}] {detail.agreement_id} — "
              f"{detail.property}")
        print(f"      Tenant: {detail.tenant} | Landlord: "
              f"{detail.landlord}")
        print(f"      Rent {format_naira(detail.monthly_rent)}/month x "
              f"{detail.term_months} months paid in | Released "
              f"{detail.months_released} month(s) | Held "
              f"{format_naira(detail.held)} | Released "
              f"{format_naira(detail.released_gross)}")
        print(f"      Next: {detail.next_action}")


def _print_agreement(agreement_id: str) -> None:
    detail = agreement_summary(agreement_id)
    print(f"\nAgreement {detail.agreement_id} — {detail.property} "
          f"(DEMO data)")
    print("=" * 64)
    print(f"Tenant: {detail.tenant}")
    print(f"Landlord: {detail.landlord}")
    print(f"Monthly rent: {format_naira(detail.monthly_rent)} | Term: "
          f"{detail.term_months} months paid into escrow upfront | "
          f"Status: {detail.status}")
    print(f"Deposited into escrow: {format_naira(detail.deposited)}")
    print(f"Released to landlord (gross): "
          f"{format_naira(detail.released_gross)} over "
          f"{detail.months_released} month(s)")
    print(f"Demo fees charged (1% per release): "
          f"{format_naira(detail.fees)}")
    print(f"Received by landlord (net): "
          f"{format_naira(detail.net_to_landlord)}")
    if detail.refunded:
        print(f"Refunded to tenant: {format_naira(detail.refunded)}")
    print(f"Held in escrow (ledger): {format_naira(detail.held)}")
    if detail.held_recorded != detail.held:
        print(f"Held as recorded on the agreement: "
              f"{format_naira(detail.held_recorded)} — DOES NOT MATCH "
              f"the ledger (see the audit report)")
    print(f"Months remaining: {detail.months_remaining}")
    print(f"\nWhat happens next: {detail.next_action}")
    disputes = disputes_for_agreement(agreement_id)
    if disputes:
        print("\nDisputes:")
        for dispute in disputes:
            print(f"  [{dispute.status}] Raised {dispute.raised_date} "
                  f"by {dispute.raised_by}: {dispute.reason}")
            if dispute.resolved_date:
                print(f"      Resolved {dispute.resolved_date}: "
                      f"{dispute.resolution}")
    else:
        print("\nDisputes: none.")
    _print_schedule(agreement_id)


def _print_schedule(agreement_id: str) -> None:
    detail = agreement_summary(agreement_id)
    print(f"\nMonthly release schedule — {detail.agreement_id} "
          f"(DEMO data)")
    print("=" * 64)
    print("One month's rent is released to the landlord each month "
          "(minus the 1% demo fee). A dispute freezes the next "
          "release; a refund closes the agreement early.")
    for slot in release_schedule(agreement_id):
        net = slot.amount - slot.fee
        print(f"  Month {slot.month:>2}: due {slot.due_date} — "
              f"{format_naira(slot.amount)} (fee "
              f"{format_naira(slot.fee)}, landlord receives "
              f"{format_naira(net)}) [{slot.status}]")


def _print_ledger(agreement_id: str | None = None) -> None:
    entries = (entries_for_agreement(agreement_id) if agreement_id
               else DEMO_LEDGER)
    title = (f"ledger for {agreement_id}" if agreement_id
             else "full ledger")
    print(f"\nRentEscrow — {title} (DEMO data)")
    print("=" * 64)
    print("Every deposit, release, dispute and refund, timestamped, "
          "in entry order.")
    for entry in entries:
        fee = (f" | fee {format_naira(entry.fee)}"
               if entry.kind == "release" else "")
        month = (f" | month {entry.month}"
                 if entry.month is not None else "")
        print(f"  {entry.entry_id} | {entry.timestamp} | "
              f"{entry.kind:<16} | {entry.party} | "
              f"{format_naira(entry.amount)}{fee}{month}"
              + (f" — {entry.note}" if entry.note else ""))


def _print_disputes() -> None:
    print("\nRentEscrow — disputes (DEMO data)")
    print("=" * 64)
    print("Raise a dispute and the next release is frozen until it is "
          "resolved: either the releases resume, or the remaining "
          "escrow is refunded to the tenant.")
    if not DEMO_DISPUTES:
        print("No disputes on record.")
        return
    for dispute in DEMO_DISPUTES:
        print(f"\n  {dispute.agreement_id} [{dispute.status}] — raised "
              f"{dispute.raised_date} by {dispute.raised_by}")
        print(f"    Reason: {dispute.reason}")
        if dispute.resolved_date:
            print(f"    Resolved {dispute.resolved_date}: "
                  f"{dispute.resolution}")
        else:
            detail = agreement_summary(dispute.agreement_id)
            print(f"    Still open: {format_naira(detail.held)} held "
                  f"in escrow while the dispute is open.")


def _print_audit() -> None:
    report = audit_escrow()
    print("\nRentEscrow — audit report (DEMO data)")
    print("=" * 64)
    print(f"Checked {report.entries_checked} ledger entries across "
          f"{report.agreements_checked} agreements. Demo fee: "
          f"{FEE_RATE:.0%} of each release.")
    print(f"Total deposited: {format_naira(report.total_deposited)} | "
          f"Total released (gross): "
          f"{format_naira(report.total_released_gross)} | Total fees: "
          f"{format_naira(report.total_fees)} | Total refunded: "
          f"{format_naira(report.total_refunded)}")
    if report.clean:
        print("\nNo discrepancies found — the escrow ledger balances.")
    else:
        print(f"\n{len(report.flags)} discrepancy flag(s):")
        for number, flag in enumerate(report.flags, 1):
            print(f"\n  {number}. [{flag.flag_type}] "
                  f"({flag.agreement_id})")
            print(f"     {flag.detail}")
    print("\nWhat to do:")
    print("  - A release made while a dispute was open should be "
          "reversed or agreed in writing by both sides — the "
          "dispute freezes the next release.")
    print("  - A fee that does not match the stated 1% should be "
          "corrected on the release entry, with the correction "
          "itself recorded as a new entry.")
    print("  - A held balance that does not match the ledger needs "
          "the agreement record updated to what the ledger shows.")
    print("  - More released than deposited means money went out "
          "that was never paid in — the extra release must be "
          "recovered or agreed in writing.")
    print("  - This is DEMO data: the flags above are fictional "
          "examples, not findings about any real tenancy or person.")


def _summary_json() -> dict:
    summary = escrow_summary()
    report = audit_escrow()
    return {
        "demo": True,
        "currency": "NGN",
        "fee_rate": FEE_RATE,
        "agreement_count": summary.agreement_count,
        "active_count": summary.active_count,
        "dispute_count": summary.dispute_count,
        "completed_count": summary.completed_count,
        "total_deposited": summary.total_deposited,
        "total_released_gross": summary.total_released_gross,
        "total_fees": summary.total_fees,
        "total_net_to_landlords": summary.total_net_to_landlords,
        "total_refunded": summary.total_refunded,
        "total_held": summary.total_held,
        "total_held_recorded": summary.total_held_recorded,
        "flag_count": summary.flag_count,
        "agreements": [
            {
                "agreement_id": detail.agreement_id,
                "property": detail.property,
                "tenant": detail.tenant,
                "landlord": detail.landlord,
                "monthly_rent": detail.monthly_rent,
                "term_months": detail.term_months,
                "status": detail.status,
                "deposited": detail.deposited,
                "released_gross": detail.released_gross,
                "fees": detail.fees,
                "net_to_landlord": detail.net_to_landlord,
                "refunded": detail.refunded,
                "held": detail.held,
                "held_recorded": detail.held_recorded,
                "months_released": detail.months_released,
                "months_remaining": detail.months_remaining,
                "next_release_date": detail.next_release_date,
                "next_action": detail.next_action,
                "demo": True,
            }
            for detail in (agreement_summary(a)
                           for a in agreement_ids())
        ],
        "flags": [
            {
                "type": flag.flag_type,
                "agreement_id": flag.agreement_id,
                "detail": flag.detail,
                "demo": True,
            }
            for flag in report.flags
        ],
    }


def _agreement_json(agreement_id: str) -> dict:
    detail = agreement_summary(agreement_id)
    return {
        "agreement_id": detail.agreement_id,
        "property": detail.property,
        "tenant": detail.tenant,
        "landlord": detail.landlord,
        "monthly_rent": detail.monthly_rent,
        "term_months": detail.term_months,
        "status": detail.status,
        "demo": True,
        "currency": "NGN",
        "fee_rate": FEE_RATE,
        "deposited": detail.deposited,
        "released_gross": detail.released_gross,
        "fees": detail.fees,
        "net_to_landlord": detail.net_to_landlord,
        "refunded": detail.refunded,
        "held": detail.held,
        "held_recorded": detail.held_recorded,
        "months_released": detail.months_released,
        "months_remaining": detail.months_remaining,
        "next_release_date": detail.next_release_date,
        "next_action": detail.next_action,
        "schedule": [
            {
                "month": slot.month,
                "due_date": slot.due_date,
                "amount": slot.amount,
                "fee": slot.fee,
                "status": slot.status,
                "demo": True,
            }
            for slot in release_schedule(agreement_id)
        ],
    }


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _simulate_dispute_flow() -> None:
    """Try the dispute flow on a throwaway copy of the DEMO data.

    Nothing is saved: the built-in DEMO data is never changed.
    """
    agreements, entries, disputes = fresh_demo_state()
    print("\nDispute-flow simulation (DEMO data — in-memory only, "
          "nothing is saved)")
    print("Raise a dispute, watch the next release freeze, then "
          "resolve it by resuming releases or refunding the tenant.")
    print("\nAgreements you can use:")
    for agreement_id in agreement_ids():
        detail = agreement_summary(agreement_id, agreements, entries)
        print(f"  {detail.agreement_id} [{detail.status}] — "
              f"{detail.property}")
    agreement_id = _ask("Agreement ID (e.g. RE-001): ")
    try:
        detail = agreement_summary(agreement_id, agreements, entries)
    except ValueError as exc:
        print(f"Error: {exc}")
        return
    print(f"\n{detail.agreement_id} [{detail.status}] — held "
          f"{format_naira(detail.held)}, released "
          f"{detail.months_released} of {detail.term_months} months.")
    raised_by = _ask("Who raises the dispute (tenant or landlord "
                     "name)? ")
    reason = _ask("Reason for the dispute: ")
    try:
        dispute = raise_dispute(agreements, entries, disputes,
                                agreement_id, raised_by or detail.tenant,
                                reason or "No reason given (DEMO)")
    except ValueError as exc:
        print(f"Error: {exc}")
        return
    print(f"\nDispute raised on {dispute.agreement_id} — status is "
          f"now DISPUTE and the next release is frozen.")
    try:
        release_next_month(agreements, entries, agreement_id)
        print("ERROR: a release went through during the dispute — "
              "that should not happen.")
    except ValueError as exc:
        print(f"Release attempt blocked, as it should be: {exc}")
    outcome = _ask("Resolve it how — 'release' (resume releases) or "
                   "'refund' (refund the tenant)? ").lower()
    try:
        resolved = resolve_dispute(agreements, entries, disputes,
                                   agreement_id, outcome)
    except ValueError as exc:
        print(f"Error: {exc}")
        return
    detail = agreement_summary(agreement_id, agreements, entries)
    print(f"\nResolved [{resolved.status}]: {resolved.resolution}")
    print(f"{detail.agreement_id} is now [{detail.status}] — held "
          f"{format_naira(detail.held)}, released "
          f"{format_naira(detail.released_gross)}, refunded "
          f"{format_naira(detail.refunded)}.")
    print(f"Next: {detail.next_action}")
    print("\n(End of simulation — the built-in DEMO data is unchanged.)")


def _interactive() -> None:
    print("RentEscrow (DEMO data — fictional tenancies, demo naira "
          "figures only)\n")
    while True:
        print("  1. Escrow book summary")
        print("  2. Agreement detail")
        print("  3. Release schedule")
        print("  4. Full ledger")
        print("  5. Disputes")
        print("  6. Audit report")
        print("  7. Simulate the dispute flow")
        print("  0. Quit")
        choice = _ask("Choose 0–7: ")
        if choice == "0":
            print("Goodbye.")
            return
        if choice == "1":
            _print_summary()
        elif choice == "2":
            print("\nAgreements:")
            for number, agreement_id in enumerate(agreement_ids(), 1):
                detail = agreement_summary(agreement_id)
                print(f"  {number}. {agreement_id} [{detail.status}] — "
                      f"{detail.property}")
            pick = _ask("Choose an agreement by number or ID: ")
            try:
                index = int(pick)
                agreement_id = agreement_ids()[index - 1]
            except (ValueError, IndexError):
                agreement_id = pick
            try:
                _print_agreement(agreement_id)
            except ValueError as exc:
                print(f"Error: {exc}")
        elif choice == "3":
            pick = _ask("Agreement ID (e.g. RE-001): ")
            try:
                _print_schedule(pick)
            except ValueError as exc:
                print(f"Error: {exc}")
        elif choice == "4":
            _print_ledger()
        elif choice == "5":
            _print_disputes()
        elif choice == "6":
            _print_audit()
        elif choice == "7":
            _simulate_dispute_flow()
        else:
            print(f"Unknown choice: {choice!r} — pick 0–7.")
        print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="RentEscrow — rent paid into escrow, released "
                    "monthly to the landlord, with a dispute ledger. "
                    "Fictional DEMO data only."
    )
    parser.add_argument("--example", action="store_true",
                        help="Print the built-in DEMO escrow summary "
                             "and audit report")
    parser.add_argument("--summary", action="store_true",
                        help="Print the escrow book summary")
    parser.add_argument("--agreement", metavar="ID",
                        help="Print one agreement's detail, disputes "
                             "and release schedule (e.g. RE-001)")
    parser.add_argument("--schedule", metavar="ID",
                        help="Print one agreement's monthly release "
                             "schedule (e.g. RE-001)")
    parser.add_argument("--ledger", action="store_true",
                        help="Print the full timestamped ledger")
    parser.add_argument("--disputes", action="store_true",
                        help="Print the disputes and their outcomes")
    parser.add_argument("--audit", action="store_true",
                        help="Print the audit report with discrepancy "
                             "flags")
    parser.add_argument("--interactive", action="store_true",
                        help="Browse the escrow book interactively")
    parser.add_argument("--json", action="store_true",
                        help="Print the result as JSON")
    args = parser.parse_args(argv)

    try:
        if args.example:
            if args.json:
                print(json.dumps(_summary_json(), indent=2))
            else:
                _print_summary()
                _print_audit()
        elif args.agreement:
            if args.json:
                print(json.dumps(_agreement_json(args.agreement),
                                 indent=2))
            else:
                _print_agreement(args.agreement)
        elif args.schedule:
            _print_schedule(args.schedule)
        elif args.summary:
            if args.json:
                print(json.dumps(_summary_json(), indent=2))
            else:
                _print_summary()
        elif args.ledger:
            _print_ledger()
        elif args.disputes:
            _print_disputes()
        elif args.audit:
            _print_audit()
        elif args.interactive or len(sys.argv) == 1:
            _interactive()
        else:
            _print_summary()
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
