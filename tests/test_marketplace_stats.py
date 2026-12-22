"""Offline refresh safeguards. All writes use temporary files; no Gallery API calls."""
import copy
import importlib.util
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("marketplace_stats", ROOT / "scripts/update_marketplace_stats.py")
stats = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stats)


class MarketplaceRefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "marketplace.json"
        self.now = datetime(2030, 1, 2, 12, tzinfo=timezone.utc)
        self.expected = [{"id": f"Publisher.tool-{i}", "name": f"Tool {i}", "installs": n,
                          "version": "1.0.0", "published": "2029-01-01", "updated": "2029-02-01",
                          "url": stats.ITEM_URL.format(id=f"Publisher.tool-{i}"),
                          "icon": "https://example.test/assets/" + stats.ICON_ASSET, "status": "public"}
                         for i, n in enumerate([320, 210, 40])]
        self.original = stats.render({"source_url": "https://example.test/publisher"}, self.expected, self.now)
        self.path.write_text(json.dumps(self.original))
        self.no_network = patch.object(stats, "fetch", side_effect=AssertionError("Unexpected network access"))
        self.no_network.start()
        self.addCleanup(self.no_network.stop)
        self.addCleanup(setattr, stats, "CI", False)

    def response(self, counts=None):
        counts = counts if counts is not None else [r["installs"] for r in self.expected]
        return {"results": [{"extensions": [
            {"publisher": {"publisherName": "Publisher"}, "extensionName": f"tool-{i}",
             "displayName": f"Tool {i}", "flags": "validated, public",
             "statistics": [{"statisticName": "install", "value": n}],
             "versions": [{"version": "1.0.0", "assetUri": "https://example.test/assets"}],
             "publishedDate": "2029-01-01T00:00:00Z", "lastUpdated": "2029-02-01T00:00:00Z"}
            for i, n in enumerate(counts)]}]}

    def update(self, response=None, **kwargs):
        with redirect_stdout(io.StringIO()):
            return stats.update(str(self.path), response if response is not None else self.response(),
                                now=self.now, **kwargs)

    def assert_rejected_without_write(self, response):
        before = self.path.read_bytes()
        with self.assertRaises(stats.UpdateError):
            self.update(response)
        self.assertEqual(self.path.read_bytes(), before)

    def test_complete_response_keeps_expected_extension_order(self):
        response = self.response()
        response["results"][0]["extensions"].reverse()
        fresh = stats.parse(response, self.expected)
        self.assertEqual([r["id"] for r in fresh], [r["id"] for r in self.expected])

    def test_missing_extension_rejects_entire_response(self):
        response = self.response()
        response["results"][0]["extensions"].pop()
        self.assert_rejected_without_write(response)

    def test_wrong_publisher_rejects_entire_response(self):
        response = self.response()
        response["results"][0]["extensions"][0]["publisher"]["publisherName"] = "Other"
        self.assert_rejected_without_write(response)

    def test_unpublished_extension_rejects_entire_response(self):
        response = self.response()
        response["results"][0]["extensions"][0]["flags"] = "validated"
        self.assert_rejected_without_write(response)

    def test_duplicate_extension_is_rejected(self):
        response = self.response()
        response["results"][0]["extensions"].append(copy.deepcopy(response["results"][0]["extensions"][0]))
        self.assert_rejected_without_write(response)

    def test_invalid_install_values_are_rejected(self):
        for value in [True, False, -1, 1.25, "320", None]:
            with self.subTest(value=value):
                self.assert_rejected_without_write(self.response([value, 210, 40]))

    def test_integral_api_float_is_accepted(self):
        fresh = stats.parse(self.response([320.0, 210, 40]), self.expected)
        self.assertEqual(fresh[0]["installs"], 320)
        self.assertIs(type(fresh[0]["installs"]), int)

    def test_download_count_does_not_substitute_for_installs(self):
        response = self.response()
        response["results"][0]["extensions"][0]["statistics"] = [{"statisticName": "downloadCount", "value": 999}]
        self.assert_rejected_without_write(response)

    def test_missing_version_is_rejected(self):
        response = self.response()
        response["results"][0]["extensions"][0]["versions"] = []
        self.assert_rejected_without_write(response)

    def test_malformed_response_is_rejected(self):
        for response in [{}, {"results": []}, {"results": [{"extensions": None}]}]:
            with self.subTest(response=response):
                self.assert_rejected_without_write(response)

    def test_unchanged_response_preserves_snapshot_bytes_and_dates(self):
        before = self.path.read_bytes()
        self.assertEqual(self.update(), "unchanged")
        self.assertEqual(self.path.read_bytes(), before)

    def test_newer_valid_counts_are_preserved_without_a_fixed_total(self):
        counts = [r["installs"] + delta for r, delta in zip(self.expected, [9, 6, 4])]
        self.assertEqual(self.update(self.response(counts)), "updated")
        result = json.loads(self.path.read_text())
        self.assertEqual([r["installs"] for r in result["extensions"]], counts)
        self.assertEqual(result["total_installs"], sum(counts))
        self.assertEqual(result["source"], "Visual Studio Marketplace")
        self.assertEqual(result["as_of"], self.now.strftime("%Y-%m-%d"))
        self.assertIn("not unique or active users", result["metric_note"])

    def test_partial_invalid_response_preserves_even_newer_local_figures(self):
        counts = [r["installs"] + 80 for r in self.expected]
        self.update(self.response(counts))
        response = self.response([999, 999, True])
        self.assert_rejected_without_write(response)

    def test_small_downward_correction_is_accepted(self):
        counts = [318, 210, 40]
        self.assertEqual(self.update(self.response(counts)), "updated")
        self.assertEqual(json.loads(self.path.read_text())["total_installs"], sum(counts))

    def test_large_decrease_keeps_displayed_values_and_records_pending(self):
        self.assertEqual(self.update(self.response([200, 210, 40])), "pending")
        result = json.loads(self.path.read_text())
        self.assertEqual(result["total_installs"], self.original["total_installs"])
        self.assertEqual(result["retrieved_at"], self.original["retrieved_at"])
        self.assertEqual(result["pending_review"]["installs"], {"Publisher.tool-0": 200})

    def test_unconfirmed_large_drop_from_live_retry_is_ignored(self):
        before = self.path.read_bytes()
        self.assertEqual(self.update(self.response([200, 210, 40]), confirm_fetch=self.response), "unchanged")
        self.assertEqual(self.path.read_bytes(), before)

    def test_pending_drop_does_not_become_public_before_confirmation_window(self):
        self.update(self.response([200, 210, 40]))
        before = self.path.read_bytes()
        self.now += timedelta(hours=stats.CONFIRM_HOURS - 1)
        self.assertEqual(self.update(self.response([200, 210, 40])), "pending")
        self.assertEqual(self.path.read_bytes(), before)

    def test_sustained_drop_is_accepted_after_confirmation_window(self):
        self.update(self.response([200, 210, 40]))
        self.now += timedelta(hours=stats.CONFIRM_HOURS)
        self.assertEqual(self.update(self.response([200, 210, 40])), "updated")
        result = json.loads(self.path.read_text())
        self.assertEqual(result["total_installs"], 200 + 210 + 40)
        self.assertNotIn("pending_review", result)

    def test_recovery_clears_pending_but_keeps_accepted_dates(self):
        self.update(self.response([200, 210, 40]))
        self.assertEqual(self.update(), "updated")
        result = json.loads(self.path.read_text())
        self.assertNotIn("pending_review", result)
        self.assertEqual(result["retrieved_at"], self.original["retrieved_at"])

    def test_zero_drop_never_becomes_public_automatically(self):
        self.assert_rejected_without_write(self.response([0, 210, 40]))

    def test_dry_run_never_writes(self):
        before = self.path.read_bytes()
        self.assertEqual(self.update(self.response([330, 220, 45]), dry_run=True), "dry-run")
        self.assertEqual(self.path.read_bytes(), before)

    def test_ci_failure_warns_without_destroying_the_last_good_snapshot(self):
        response = Path(self.tmp.name) / "invalid.json"
        response.write_text(json.dumps({}))
        before = self.path.read_bytes()
        with redirect_stdout(io.StringIO()) as output:
            code = stats.main(["--data", str(self.path), "--response-file", str(response), "--ci"])
        self.assertEqual(code, 0)
        self.assertIn("::warning", output.getvalue())
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
