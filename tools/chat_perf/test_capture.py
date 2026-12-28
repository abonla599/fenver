"""Host regression tests. No browser, account, network or Android required."""
import unittest

from capture import COUNT, digest, summarize


def fixture():
    traces = {"empty": [], "long": []}
    streams = []
    for key, samples in traces.items():
        for phase in ["load", "focus"] + (["scroll"] if key == "long" else []):
            samples.extend(dict(phase=phase, heap=5, t=t) for t in [1, 11, 31])
    for i, phase in enumerate(["send", "cancel", "retry"]):
        n = 1 if i == 1 else COUNT
        content = "".join(f"回合{i}段{k:03d}🌙。" for k in range(n))
        streams.append(dict(sha256=digest(content), chars=len(content), cancelled=i == 1,
                            writes_ms=list(range(n + 2))))
        t = 100 * (1 + i)
        samples = traces["long"]
        samples.append(dict(action="regen" if i else "sendBtn", t=t))
        samples.append(dict(phase=phase, t=t + 10, chars=9, heap=10))
        if i == 1:
            samples.append(dict(action="stopBtn", t=t + 15))
        samples.append(dict(phase=phase, t=t + 30, chars=0, heap=20))
    return dict(traces=traces, streams=streams)


class TestTrace(unittest.TestCase):
    def test_separate_clocks(self):
        report = summarize(fixture())
        self.assertEqual(report["long_send"]["first_dom_ms"], 10)
        self.assertEqual(report["long_cancel"]["stop_to_clear_ms"], 15)
        self.assertEqual(report["empty_load"]["raf_p95_ms"], 19.5)
        self.assertEqual(report["long_retry"]["end_to_end_chars_per_s"], 36000)

    def test_reject_corrupt_stream(self):
        for key, value in [("sha256", "wrong"), ("writes_ms", [0, 1, 2]),
                           ("cancelled", True), ("chars", 0)]:
            with self.subTest(key=key), self.assertRaises(AssertionError):
                data = fixture()
                data["streams"][0][key] = value
                summarize(data)

    def test_reject_missing_stop_or_live_sample(self):
        for field, value in [("action", "stopBtn"), ("chars", 9)]:
            with self.subTest(field=field), self.assertRaises(AssertionError):
                data = fixture()
                data["traces"]["long"] = [s for s in data["traces"]["long"] if s.get(field) != value]
                summarize(data)
