"""Tests for RentEscrow."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from checker import (  # noqa: E402
    DEMO_AGREEMENTS,
    DEMO_DISPUTES,
    DEMO_LEDGER,
    FEE_RATE,
    Agreement,
    Dispute,
    LedgerEntry,
    agreement_ids,
    agreement_summary,
    audit_escrow,
    disputes_for_agreement,
    entries_for_agreement,
    escrow_summary,
    fee_for,
    find_agreement,
    format_naira,
    fresh_demo_state,
    held_in_escrow,
    months_released,
    next_action_for,
    open_dispute,
    raise_dispute,
    release_next_month,
    release_schedule,
    resolve_dispute,
    total_deposited,
    total_fees_recorded,
    total_refunded,
    total_released_gross,
)

HERE = Path(__file__).parent.parent

EXPECTED_IDS = ["RE-001", "RE-002", "RE-003", "RE-004", "RE-005", "RE-006"]


def clean_escrow():
    """A small one-agreement escrow with no discrepancies."""
    agreements = [Agreement("T-001", "1 Test Close (DEMO)",
                            "Test Tenant (DEMO)", "Test Landlord (DEMO)",
                            100_000, 3, "2026-01-01", "ACTIVE",
                            200_000, "2026-03-01")]
    entries = [
        LedgerEntry("T-001-D1", "T-001", "2026-01-01 09:00", "deposit",
                    "Test Tenant (DEMO)", 300_000,
                    note="3 months x ₦100,000 paid into escrow"),
        LedgerEntry("T-001-R1", "T-001", "2026-02-01 09:00", "release",
                    "Test Landlord (DEMO)", 100_000, 1_000, 1,
                    "Month 1 release to landlord"),
    ]
    return agreements, entries, []


class TestDemoData(unittest.TestCase):
    def test_six_agreements(self):
        self.assertEqual(len(DEMO_AGREEMENTS), 6)
        self.assertEqual(agreement_ids(), EXPECTED_IDS)

    def test_every_demo_name_is_labelled_demo(self):
        for agreement in DEMO_AGREEMENTS:
            with self.subTest(agreement=agreement.agreement_id):
                self.assertIn("(DEMO)", agreement.property)
                self.assertIn("(DEMO)", agreement.tenant)
                self.assertIn("(DEMO)", agreement.landlord)

    def test_fee_rate_is_one_percent(self):
        self.assertEqual(FEE_RATE, 0.01)
        self.assertEqual(fee_for(150_000), 1_500)
        self.assertEqual(fee_for(200_000), 2_000)
        self.assertEqual(fee_for(120_000), 1_200)
        self.assertEqual(fee_for(250_000), 2_500)
        self.assertEqual(fee_for(100_000), 1_000)
        self.assertEqual(fee_for(180_000), 1_800)

    def test_statuses(self):
        statuses = {a.agreement_id: a.status for a in DEMO_AGREEMENTS}
        self.assertEqual(statuses, {
            "RE-001": "ACTIVE", "RE-002": "DISPUTE",
            "RE-003": "ACTIVE", "RE-004": "COMPLETED",
            "RE-005": "COMPLETED", "RE-006": "ACTIVE",
        })

    def test_ledger_has_forty_two_entries(self):
        self.assertEqual(len(DEMO_LEDGER), 42)

    def test_ledger_entries_are_timestamped(self):
        for entry in DEMO_LEDGER:
            with self.subTest(entry=entry.entry_id):
                self.assertTrue(entry.timestamp)
                self.assertIn(entry.kind, ("deposit", "release",
                                           "dispute_raised",
                                           "dispute_resolved", "refund"))
                self.assertGreaterEqual(entry.amount, 0)

    def test_ledger_covers_two_disputes(self):
        self.assertEqual(len(DEMO_DISPUTES), 2)
        self.assertEqual([d.agreement_id for d in DEMO_DISPUTES],
                         ["RE-002", "RE-005"])
        self.assertEqual(DEMO_DISPUTES[0].status, "OPEN")
        self.assertEqual(DEMO_DISPUTES[1].status, "RESOLVED_REFUND")

    def test_format_naira(self):
        self.assertEqual(format_naira(150_000), "₦150,000")
        self.assertEqual(format_naira(1_800_000), "₦1,800,000")
        self.assertEqual(format_naira(0), "₦0")
        self.assertEqual(format_naira(-250_000), "-₦250,000")

    def test_find_agreement_is_case_insensitive(self):
        self.assertEqual(find_agreement("re-001").agreement_id, "RE-001")
        self.assertEqual(find_agreement("  RE-006 ").agreement_id,
                         "RE-006")

    def test_unknown_agreement_raises(self):
        with self.assertRaises(ValueError):
            find_agreement("RE-999")


class TestAgreementSummary(unittest.TestCase):
    def test_re001_clean_active_tenancy(self):
        detail = agreement_summary("RE-001")
        self.assertEqual(detail.deposited, 1_800_000)
        self.assertEqual(detail.released_gross, 750_000)
        self.assertEqual(detail.fees, 7_500)
        self.assertEqual(detail.net_to_landlord, 742_500)
        self.assertEqual(detail.refunded, 0)
        self.assertEqual(detail.held, 1_050_000)
        self.assertEqual(detail.held_recorded, 1_050_000)
        self.assertEqual(detail.months_released, 5)
        self.assertEqual(detail.months_remaining, 7)
        self.assertEqual(detail.months_paid_into_escrow, 12)
        self.assertEqual(detail.status, "ACTIVE")
        self.assertIn("2026-07-01", detail.next_action)
        self.assertIn("₦150,000", detail.next_action)

    def test_re002_disputed_tenancy(self):
        detail = agreement_summary("RE-002")
        self.assertEqual(detail.deposited, 2_400_000)
        self.assertEqual(detail.released_gross, 800_000)
        self.assertEqual(detail.fees, 8_000)
        self.assertEqual(detail.net_to_landlord, 792_000)
        self.assertEqual(detail.held, 1_600_000)
        self.assertEqual(detail.months_released, 4)
        self.assertEqual(detail.status, "DISPUTE")
        self.assertIn("on hold", detail.next_action)
        self.assertIsNotNone(open_dispute("RE-002"))
        self.assertEqual(open_dispute("RE-002").raised_by,
                         "Funke Adeyemi (DEMO)")

    def test_re003_fee_undercharged(self):
        detail = agreement_summary("RE-003")
        self.assertEqual(detail.deposited, 1_440_000)
        self.assertEqual(detail.released_gross, 960_000)
        self.assertEqual(detail.fees, 8_400)  # one release fee is ₦0
        self.assertEqual(detail.net_to_landlord, 951_600)
        self.assertEqual(detail.held, 480_000)
        self.assertEqual(detail.months_released, 8)
        self.assertEqual(detail.status, "ACTIVE")

    def test_re004_completed_but_over_released(self):
        detail = agreement_summary("RE-004")
        self.assertEqual(detail.deposited, 3_000_000)
        self.assertEqual(detail.released_gross, 3_250_000)
        self.assertEqual(detail.fees, 32_500)
        self.assertEqual(detail.net_to_landlord, 3_217_500)
        self.assertEqual(detail.held, -250_000)
        self.assertEqual(detail.months_released, 13)
        self.assertEqual(detail.months_remaining, 0)
        self.assertEqual(detail.status, "COMPLETED")

    def test_re005_refunded_tenancy(self):
        detail = agreement_summary("RE-005")
        self.assertEqual(detail.deposited, 600_000)
        self.assertEqual(detail.released_gross, 200_000)
        self.assertEqual(detail.fees, 2_000)
        self.assertEqual(detail.net_to_landlord, 198_000)
        self.assertEqual(detail.refunded, 400_000)
        self.assertEqual(detail.held, 0)
        self.assertEqual(detail.held_recorded, 400_000)
        self.assertEqual(detail.months_released, 2)
        self.assertEqual(detail.status, "COMPLETED")
        self.assertIn("refunded", detail.next_action)

    def test_re006_new_tenancy_nothing_released(self):
        detail = agreement_summary("RE-006")
        self.assertEqual(detail.deposited, 2_160_000)
        self.assertEqual(detail.released_gross, 0)
        self.assertEqual(detail.fees, 0)
        self.assertEqual(detail.held, 2_160_000)
        self.assertEqual(detail.months_released, 0)
        self.assertEqual(detail.months_remaining, 12)
        self.assertEqual(detail.status, "ACTIVE")
        self.assertIn("2026-07-01", detail.next_action)

    def test_held_is_deposit_minus_releases_minus_refunds(self):
        for agreement_id in EXPECTED_IDS:
            with self.subTest(agreement=agreement_id):
                self.assertEqual(
                    held_in_escrow(agreement_id),
                    total_deposited(agreement_id)
                    - total_released_gross(agreement_id)
                    - total_refunded(agreement_id))

    def test_entries_for_agreement_counts(self):
        self.assertEqual(len(entries_for_agreement("RE-001")), 6)
        self.assertEqual(len(entries_for_agreement("RE-002")), 6)
        self.assertEqual(len(entries_for_agreement("RE-003")), 9)
        self.assertEqual(len(entries_for_agreement("RE-004")), 14)
        self.assertEqual(len(entries_for_agreement("RE-005")), 6)
        self.assertEqual(len(entries_for_agreement("RE-006")), 1)

    def test_total_fees_recorded(self):
        self.assertEqual(total_fees_recorded("RE-001"), 7_500)
        self.assertEqual(total_fees_recorded("RE-003"), 8_400)


class TestReleaseSchedule(unittest.TestCase):
    def test_re001_five_released_seven_scheduled(self):
        slots = release_schedule("RE-001")
        self.assertEqual(len(slots), 12)
        self.assertEqual([s.status for s in slots],
                         ["RELEASED"] * 5 + ["SCHEDULED"] * 7)
        self.assertEqual(slots[0].due_date, "2026-02-01")
        self.assertEqual(slots[4].due_date, "2026-06-01")
        self.assertEqual(slots[11].due_date, "2027-01-01")
        self.assertTrue(all(s.amount == 150_000 and s.fee == 1_500
                            for s in slots))

    def test_re002_disputed_months_are_held(self):
        slots = release_schedule("RE-002")
        self.assertEqual(len(slots), 12)
        self.assertEqual([s.status for s in slots],
                         ["RELEASED"] * 4 + ["HELD"] * 8)

    def test_re005_refunded_months_are_refunded(self):
        slots = release_schedule("RE-005")
        self.assertEqual(len(slots), 6)
        self.assertEqual([s.status for s in slots],
                         ["RELEASED"] * 2 + ["REFUNDED"] * 4)

    def test_re004_twelve_months_all_released(self):
        slots = release_schedule("RE-004")
        self.assertEqual(len(slots), 12)
        self.assertTrue(all(s.status == "RELEASED" for s in slots))
        self.assertEqual(slots[11].due_date, "2027-01-01")

    def test_re006_all_scheduled(self):
        slots = release_schedule("RE-006")
        self.assertEqual(len(slots), 12)
        self.assertTrue(all(s.status == "SCHEDULED" for s in slots))
        self.assertEqual(slots[0].due_date, "2026-07-01")
        self.assertEqual(slots[11].due_date, "2027-06-01")

    def test_unknown_agreement_raises(self):
        with self.assertRaises(ValueError):
            release_schedule("RE-999")


class TestDisputeFlow(unittest.TestCase):
    def test_raise_dispute_freezes_release(self):
        agreements, entries, disputes = fresh_demo_state()
        dispute = raise_dispute(agreements, entries, disputes,
                                "RE-001", "Adaeze Okafor (DEMO)",
                                "No water for two weeks (DEMO)")
        self.assertEqual(dispute.status, "OPEN")
        self.assertEqual(find_agreement("RE-001", agreements).status,
                         "DISPUTE")
        self.assertIsNotNone(open_dispute("RE-001", disputes))
        with self.assertRaises(ValueError):
            release_next_month(agreements, entries, "RE-001")
        # The DEMO data itself is unchanged.
        self.assertEqual(find_agreement("RE-001").status, "ACTIVE")

    def test_resolve_dispute_release_resumes_releases(self):
        agreements, entries, disputes = fresh_demo_state()
        raise_dispute(agreements, entries, disputes, "RE-006",
                      "Chiamaka Nwosu (DEMO)", "Broken gate (DEMO)")
        resolved = resolve_dispute(agreements, entries, disputes,
                                   "RE-006", "release")
        self.assertEqual(resolved.status, "RESOLVED_RELEASE")
        self.assertEqual(find_agreement("RE-006", agreements).status,
                         "ACTIVE")
        self.assertIsNone(open_dispute("RE-006", disputes))
        entry = release_next_month(agreements, entries, "RE-006")
        self.assertEqual(entry.amount, 180_000)
        self.assertEqual(entry.fee, 1_800)
        self.assertEqual(entry.month, 1)
        self.assertEqual(held_in_escrow("RE-006", entries), 1_980_000)

    def test_resolve_dispute_refund_closes_agreement(self):
        agreements, entries, disputes = fresh_demo_state()
        raise_dispute(agreements, entries, disputes, "RE-006",
                      "Chiamaka Nwosu (DEMO)", "House not as shown (DEMO)")
        resolved = resolve_dispute(agreements, entries, disputes,
                                   "RE-006", "refund")
        self.assertEqual(resolved.status, "RESOLVED_REFUND")
        agreement = find_agreement("RE-006", agreements)
        self.assertEqual(agreement.status, "COMPLETED")
        self.assertEqual(total_refunded("RE-006", entries), 2_160_000)
        self.assertEqual(held_in_escrow("RE-006", entries), 0)
        self.assertEqual(agreement.held_recorded, 0)
        with self.assertRaises(ValueError):
            release_next_month(agreements, entries, "RE-006")

    def test_cannot_raise_dispute_on_disputed_agreement(self):
        agreements, entries, disputes = fresh_demo_state()
        with self.assertRaises(ValueError):
            raise_dispute(agreements, entries, disputes, "RE-002",
                          "Funke Adeyemi (DEMO)", "Another issue (DEMO)")

    def test_cannot_raise_dispute_on_completed_agreement(self):
        agreements, entries, disputes = fresh_demo_state()
        with self.assertRaises(ValueError):
            raise_dispute(agreements, entries, disputes, "RE-004",
                          "Tunde Balogun (DEMO)", "Too late (DEMO)")

    def test_resolve_with_no_open_dispute_raises(self):
        agreements, entries, disputes = fresh_demo_state()
        with self.assertRaises(ValueError):
            resolve_dispute(agreements, entries, disputes,
                            "RE-001", "release")

    def test_resolve_with_unknown_outcome_raises(self):
        agreements, entries, disputes = fresh_demo_state()
        raise_dispute(agreements, entries, disputes, "RE-001",
                      "Adaeze Okafor (DEMO)", "No water (DEMO)")
        with self.assertRaises(ValueError):
            resolve_dispute(agreements, entries, disputes,
                            "RE-001", "split")

    def test_release_all_months_completes_agreement(self):
        agreements, entries, disputes = fresh_demo_state()
        for month in range(1, 13):
            entry = release_next_month(agreements, entries, "RE-006")
            self.assertEqual(entry.month, month)
        agreement = find_agreement("RE-006", agreements)
        self.assertEqual(agreement.status, "COMPLETED")
        self.assertEqual(held_in_escrow("RE-006", entries), 0)
        with self.assertRaises(ValueError):
            release_next_month(agreements, entries, "RE-006")

    def test_fresh_demo_state_returns_independent_copies(self):
        first, _, _ = fresh_demo_state()
        second, _, _ = fresh_demo_state()
        first[0].status = "DISPUTE"
        self.assertEqual(second[0].status, "ACTIVE")
        self.assertEqual(DEMO_AGREEMENTS[0].status, "ACTIVE")

    def test_next_action_for_disputed_agreement(self):
        agreement = find_agreement("RE-002")
        action = next_action_for(agreement)
        self.assertIn("on hold", action)
        self.assertIn("₦1,600,000", action)


class TestAudit(unittest.TestCase):
    def test_demo_audit_finds_four_flags(self):
        report = audit_escrow()
        self.assertEqual(len(report.flags), 4)
        self.assertFalse(report.clean)
        self.assertEqual(report.entries_checked, 42)
        self.assertEqual(report.agreements_checked, 6)
        self.assertEqual(report.total_deposited, 11_400_000)
        self.assertEqual(report.total_released_gross, 5_960_000)
        self.assertEqual(report.total_fees, 58_400)
        self.assertEqual(report.total_refunded, 400_000)

    def test_demo_audit_finds_each_discrepancy_type(self):
        report = audit_escrow()
        types = [f.flag_type for f in report.flags]
        self.assertEqual(types.count("OVER_RELEASE"), 1)
        self.assertEqual(types.count("RELEASE_WHILE_DISPUTED"), 1)
        self.assertEqual(types.count("FEE_MISMATCH"), 1)
        self.assertEqual(types.count("HELD_MISMATCH"), 1)

    def test_over_release_flag_names_re004(self):
        report = audit_escrow()
        flag = report.flags_of_type("OVER_RELEASE")[0]
        self.assertEqual(flag.agreement_id, "RE-004")
        self.assertIn("₦250,000", flag.detail)
        self.assertIn("₦3,000,000", flag.detail)

    def test_release_while_disputed_flag_names_re002(self):
        report = audit_escrow()
        flag = report.flags_of_type("RELEASE_WHILE_DISPUTED")[0]
        self.assertEqual(flag.agreement_id, "RE-002")
        self.assertIn("RE-002-R4", flag.detail)
        self.assertIn("2026-05-01", flag.detail)

    def test_fee_mismatch_flag_names_re003(self):
        report = audit_escrow()
        flag = report.flags_of_type("FEE_MISMATCH")[0]
        self.assertEqual(flag.agreement_id, "RE-003")
        self.assertIn("RE-003-R5", flag.detail)
        self.assertIn("₦1,200", flag.detail)

    def test_held_mismatch_flag_names_re005(self):
        report = audit_escrow()
        flag = report.flags_of_type("HELD_MISMATCH")[0]
        self.assertEqual(flag.agreement_id, "RE-005")
        self.assertIn("₦400,000", flag.detail)

    def test_clean_escrow_has_no_flags(self):
        agreements, entries, disputes = clean_escrow()
        report = audit_escrow(agreements, entries, disputes)
        self.assertTrue(report.clean)
        self.assertEqual(report.flags, [])
        self.assertEqual(report.total_deposited, 300_000)
        self.assertEqual(report.total_released_gross, 100_000)
        self.assertEqual(report.total_fees, 1_000)

    def test_over_release_detection_on_synthetic_escrow(self):
        agreements, entries, disputes = clean_escrow()
        entries.append(LedgerEntry("T-001-R9", "T-001",
                                   "2026-03-01 09:00", "release",
                                   "Test Landlord (DEMO)", 250_000,
                                   2_500, 2))
        report = audit_escrow(agreements, entries, disputes)
        self.assertEqual(len(report.flags_of_type("OVER_RELEASE")), 1)

    def test_fee_mismatch_detection_on_synthetic_escrow(self):
        agreements, entries, disputes = clean_escrow()
        entries.append(LedgerEntry("T-001-R2", "T-001",
                                   "2026-03-01 09:00", "release",
                                   "Test Landlord (DEMO)", 100_000,
                                   0, 2))
        report = audit_escrow(agreements, entries, disputes)
        self.assertEqual(len(report.flags_of_type("FEE_MISMATCH")), 1)

    def test_release_while_disputed_detection_on_synthetic_escrow(self):
        agreements, entries, disputes = clean_escrow()
        disputes.append(Dispute("T-001", "Test Tenant (DEMO)",
                                "2026-02-15 10:00",
                                "Test dispute (DEMO)", "OPEN"))
        entries.append(LedgerEntry("T-001-R2", "T-001",
                                   "2026-03-01 09:00", "release",
                                   "Test Landlord (DEMO)", 100_000,
                                   1_000, 2))
        report = audit_escrow(agreements, entries, disputes)
        self.assertEqual(
            len(report.flags_of_type("RELEASE_WHILE_DISPUTED")), 1)

    def test_held_mismatch_detection_on_synthetic_escrow(self):
        agreements, entries, disputes = clean_escrow()
        agreements[0].held_recorded = 999_999
        report = audit_escrow(agreements, entries, disputes)
        self.assertEqual(len(report.flags_of_type("HELD_MISMATCH")), 1)

    def test_release_before_dispute_is_not_flagged(self):
        agreements, entries, disputes = clean_escrow()
        disputes.append(Dispute("T-001", "Test Tenant (DEMO)",
                                "2026-02-15 10:00",
                                "Test dispute (DEMO)", "OPEN"))
        report = audit_escrow(agreements, entries, disputes)
        self.assertEqual(
            report.flags_of_type("RELEASE_WHILE_DISPUTED"), [])


class TestEscrowSummary(unittest.TestCase):
    def test_summary_totals(self):
        summary = escrow_summary()
        self.assertEqual(summary.agreement_count, 6)
        self.assertEqual(summary.active_count, 3)
        self.assertEqual(summary.dispute_count, 1)
        self.assertEqual(summary.completed_count, 2)
        self.assertEqual(summary.total_deposited, 11_400_000)
        self.assertEqual(summary.total_released_gross, 5_960_000)
        self.assertEqual(summary.total_fees, 58_400)
        self.assertEqual(summary.total_net_to_landlords, 5_901_600)
        self.assertEqual(summary.total_refunded, 400_000)
        self.assertEqual(summary.total_held, 5_040_000)
        self.assertEqual(summary.total_held_recorded, 5_440_000)
        self.assertEqual(summary.flag_count, 4)


class TestCliSmoke(unittest.TestCase):
    def test_cli_example_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"), "--example"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("RentEscrow", result.stdout)
        self.assertIn("OVER_RELEASE", result.stdout)
        self.assertIn("RELEASE_WHILE_DISPUTED", result.stdout)
        self.assertIn("FEE_MISMATCH", result.stdout)
        self.assertIn("HELD_MISMATCH", result.stdout)
        self.assertIn("DEMO data", result.stdout)

    def test_cli_example_json_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"), "--example", "--json"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertTrue(data["demo"])
        self.assertEqual(data["agreement_count"], 6)
        self.assertEqual(data["flag_count"], 4)
        self.assertEqual(data["total_deposited"], 11_400_000)
        self.assertEqual(data["total_released_gross"], 5_960_000)
        self.assertEqual(len(data["flags"]), 4)
        self.assertTrue(all(f["demo"] for f in data["flags"]))
        self.assertEqual(data["fee_rate"], 0.01)

    def test_cli_agreement_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"),
             "--agreement", "RE-002"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("Funke Adeyemi (DEMO)", result.stdout)
        self.assertIn("₦800,000", result.stdout)
        self.assertIn("on hold", result.stdout)

    def test_cli_schedule_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"),
             "--schedule", "RE-005"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("REFUNDED", result.stdout)
        self.assertIn("Month  6", result.stdout)

    def test_cli_ledger_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"), "--ledger"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("RE-004-R13", result.stdout)
        self.assertIn("refund", result.stdout)

    def test_cli_disputes_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"), "--disputes"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("RE-002", result.stdout)
        self.assertIn("RESOLVED_REFUND", result.stdout)

    def test_cli_audit_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"), "--audit"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("4 discrepancy flag(s)", result.stdout)

    def test_cli_unknown_agreement_fails(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"),
             "--agreement", "RE-999"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Error", result.stdout)


if __name__ == "__main__":
    unittest.main()
