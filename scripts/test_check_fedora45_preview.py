"""Synthetic receipt tests: no host access and no package commands."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("checker", Path(__file__).with_name("check-fedora45-preview.py"))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)
HASH = "a" * 64


def receipt(rows="", counts="", ending=None):
    return ("RPM_BEFORE " + HASH + "  -\nRPM_BEFORE_EXIT=0\nRPM_BEFORE_COUNT=1234\n" + rows +
            "Upgrading:\n example x86_64 0:2-1.fc45 updates 1 KiB\n" +
            "   replacing example x86_64 0:1-1.fc44 @System 1 KiB\n" +
            "Transaction Summary:\n Installing: 0 packages\n Upgrading: 1 packages\n Replacing: 1 packages\n" +
            counts + (ending if ending is not None else
            "Operation aborted by the user.\nSOLVER_EXIT=1\nRPM_AFTER " + HASH +
            "  -\nRPM_AFTER_EXIT=0\nRPM_AFTER_COUNT=1234\nNo offline transaction is stored.\n"))


class ReceiptTests(unittest.TestCase):
    def test_valid_is_triage_only(self):
        result = checker.check(receipt())
        self.assertTrue(result["triage_pass"])
        self.assertFalse(result["execution_authorized"])

    def test_protected_upgrade_rejected(self):
        for name in checker.PROTECTED:
            with self.subTest(name=name):
                self.assertFalse(checker.check(receipt().replace(" example ", " " + name + " "))["triage_pass"])

    def test_protected_downgrade_rejected(self):
        rows = "Downgrading:\n cri-o x86_64 0:1.32-1.fc45 fedora 1 MiB\n"
        self.assertFalse(checker.check(receipt(rows, " Downgrading: 1 packages\n"))["triage_pass"])

    def test_unreviewed_downgrade_rejected(self):
        self.assertFalse(checker.check(receipt("Downgrading:\n ipa noarch 0:1-1.fc45 fedora 1 KiB\n", " Downgrading: 1 packages\n"))["triage_pass"])

    def test_exact_reviewed_downgrade(self):
        log = receipt("Downgrading:\n ipa noarch 0:1-1.fc45 fedora 1 KiB\n", " Downgrading: 1 packages\n")
        target = {"name": "ipa", "arch": "noarch", "target_evr": "0:1-1.fc45"}
        self.assertTrue(checker.check(log, [target])["triage_pass"])
        self.assertFalse(checker.check(log.replace("0:1-1.fc45", "0:1-2.fc45"), [target])["triage_pass"])

    def test_hash_drift(self):
        self.assertFalse(checker.check(receipt().replace("RPM_AFTER " + HASH, "RPM_AFTER " + "b" * 64))["triage_pass"])

    def test_truncation(self):
        self.assertFalse(checker.check(receipt().split("RPM_AFTER")[0])["triage_pass"])

    def test_unconfirmed_abort(self):
        self.assertFalse(checker.check(receipt().replace("Operation aborted by the user.", ""))["triage_pass"])

    def test_timeout(self):
        self.assertFalse(checker.check(receipt().replace("SOLVER_EXIT=1", "SOLVER_EXIT=124"))["triage_pass"])

    def test_skips(self):
        self.assertFalse(checker.check(receipt(counts=" Skipping: 1 packages\n"))["triage_pass"])

    def test_problem_even_without_skip_count(self):
        self.assertFalse(checker.check("Problem 1: cannot install candidate\n" + receipt())["triage_pass"])

    def test_removal(self):
        self.assertFalse(checker.check(receipt("Removing:\n ipa noarch 0:1-1.fc44 @System 1 KiB\n", " Removing: 1 packages\n"))["triage_pass"])

    def test_unknown_context(self):
        self.assertFalse(checker.check(receipt("Unexpected:\n ipa noarch 0:1-1.fc45 fedora 1 KiB\n"))["triage_pass"])

    def test_duplicate_receipt(self):
        self.assertFalse(checker.check(receipt() + receipt())["triage_pass"])

    def test_downgrade_count_disagrees(self):
        self.assertFalse(checker.check(receipt(counts=" Downgrading: 2 packages\n"))["triage_pass"])

    def test_protected_old_package(self):
        log = receipt().replace("replacing example", "replacing cri-o")
        self.assertFalse(checker.check(log)["triage_pass"])

    def test_replacement_count_disagrees(self):
        self.assertFalse(checker.check(receipt().replace("Replacing: 1 packages", "Replacing: 999 packages"))["triage_pass"])

    def test_malformed_old_package(self):
        self.assertFalse(checker.check(receipt().replace("replacing example x86_64", "replacing example"))["triage_pass"])

    def test_native_split_references_one_old_identity_twice(self):
        rows = ("Installing:\n other x86_64 0:2-1.fc45 updates 1 KiB\n"
                "   replacing example x86_64 0:1-1.fc44 @System 1 KiB\n")
        log = receipt(rows).replace("Installing: 0 packages", "Installing: 1 packages")
        self.assertTrue(checker.check(log)["triage_pass"])

    def test_singular_package_summary(self):
        rows = "Downgrading:\n ipa noarch 0:1-1.fc45 fedora 1 KiB\n"
        log = receipt(rows, " Downgrading: 1 package\n")
        result = checker.check(log)
        self.assertEqual(result["summary"]["Downgrading"], 1)
        self.assertEqual(result["errors"], ["Unreviewed exact downgrade: ipa 0:1-1.fc45"])

    def test_failed_inventory_query(self):
        self.assertFalse(checker.check(receipt().replace("RPM_BEFORE_EXIT=0", "RPM_BEFORE_EXIT=1"))["triage_pass"])

    def test_empty_inventory(self):
        log = receipt().replace("COUNT=1234", "COUNT=0")
        self.assertFalse(checker.check(log)["triage_pass"])

    def test_missing_query_receipt(self):
        self.assertFalse(checker.check(receipt().replace("RPM_BEFORE_EXIT=0", ""))["triage_pass"])

    def test_inventory_count_drift(self):
        self.assertFalse(checker.check(receipt().replace("RPM_AFTER_COUNT=1234", "RPM_AFTER_COUNT=1235"))["triage_pass"])

    def test_whitespace_protected_row(self):
        self.assertFalse(checker.check(receipt().replace(" example ", "   cri-o "))["triage_pass"])

    def test_missing_upgrade_row(self):
        self.assertFalse(checker.check(receipt().replace("Upgrading: 1 packages", "Upgrading: 2 packages"))["triage_pass"])

    def test_offline_transaction_not_empty(self):
        self.assertFalse(checker.check(receipt().replace("No offline transaction is stored.", "Offline transaction is stored."))["triage_pass"])


if __name__ == "__main__":
    unittest.main()
