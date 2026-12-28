"""Offline workflow receipt/aggregation tests, no browser/network/real user data."""
from copy import deepcopy
import platform
import unittest
from run_hosted_pair import BASE, BROWSER, CAPTURE, CURRENT, FIXTURE, PLAYWRIGHT, report, validate


def synthetic_metadata():
    phase = dict(first_dom_ms=12, end_to_end_chars_per_s=480, raf_p95_ms=17, raf_max_ms=30,
                 stop_to_clear_ms=14, peak_js_heap_bytes=100)
    return dict(schema="qa51-web-v1", head=CURRENT, capture_sha256=CAPTURE, fixture_sha256=FIXTURE,
                browser=BROWSER, playwright=PLAYWRIGHT, python=platform.python_version(), os=platform.platform(),
                viewport=[1280, 800], delay_ms=15, empty_ready_ms=200, long_ready_ms=300,
                proofs=dict(send="a", cancel="a", retry="b", reload="b"),
                summary={f"long_{x}": dict(phase) for x in ("send", "cancel", "retry")},
                reading=dict(anchor=dict(top=123), settled=dict(top=124)))


class TestHostedPair(unittest.TestCase):
    def test_receipt_identity_and_conditions(self):
        d = synthetic_metadata()
        self.assertEqual(validate(d, CURRENT)["reading_delta_px"], 1)
        for key in ("head", "capture_sha256", "fixture_sha256", "browser", "playwright", "python", "os", "schema"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                invalid = deepcopy(d)
                invalid[key] = "different"
                validate(invalid, CURRENT)

    def test_reject_lost_anchor_or_projection(self):
        d = synthetic_metadata()
        d["reading"]["settled"]["top"] += 5
        with self.assertRaises(ValueError):
            validate(d, CURRENT)
        d = synthetic_metadata()
        d["proofs"]["reload"] = "different"
        with self.assertRaises(ValueError):
            validate(d, CURRENT)

    def test_reject_invalid_metric(self):
        for x in (float("nan"), float("inf"), -1, True, "12"):
            with self.subTest(value=x), self.assertRaises(ValueError):
                d = synthetic_metadata()
                d["empty_ready_ms"] = x
                validate(d, CURRENT)

    def test_exactly_five_each(self):
        rows = [{"value": n} for n in range(1, 6)]
        groups = {"baseline": rows, "candidate": rows}
        self.assertEqual(report(groups)["candidate"]["value"], {"min": 1, "median": 3, "max": 5})
        for invalid in ({"baseline": rows}, {"baseline": rows[:-1], "candidate": rows},
                        {"baseline": rows, "candidate": rows + [{}]}):
            with self.assertRaises(ValueError):
                report(invalid)
