import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

from headway_diff import compare, report, review
from headway_diff.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
PAIR = [str(ROOT / "examples" / name) for name in ("before.csv", "after.csv")]


def run(*args):
    output = io.StringIO()
    with redirect_stdout(output):
        code = main([*PAIR, *args])
    return code, output.getvalue()


class ReportTests(unittest.TestCase):
    def test_example_results(self):
        code, raw = run("--format", "json", "--fail-on-regression")
        self.assertEqual(code, 1)
        data = json.loads(raw)
        self.assertEqual(data["flags"], ["earlier_end", "fewer_departures", "longer_gap"])
        self.assertEqual(data["after"]["mean_wait_s"], 450)
        self.assertEqual(data["removed"], ["08:20:00", "08:30:00", "09:00:00"])
        self.assertEqual(data["added"], ["08:45:00"])

    def test_readme_preview_reproducible(self):
        for fmt, file in [("md", "review.md"), ("svg", "timeline.svg")]:
            code, raw = run("--format", fmt)
            self.assertEqual(code, 0)
            self.assertEqual(raw, (ROOT / "docs" / file).read_text(encoding="utf-8"))

    def test_empty_side_renders(self):
        for a, b in [([], [300]), ([300], [])]:
            data = compare(a, b)
            ElementTree.fromstring(report.timeline(data))
            self.assertIn("—", report.markdown(data))
            self.assertIn("计划发车时刻", report.html(data, "zh"))

    def test_no_regression_returns_zero(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main([PAIR[0], PAIR[0], "--fail-on-regression"]), 0)

    def test_utf8_output_and_no_clobber(self):
        with TemporaryDirectory() as temp:
            out = Path(temp) / "报告.html"
            self.assertEqual(run("--format", "html", "--lang", "zh", "-o", str(out)), (0, ""))
            html = out.read_text(encoding="utf-8")
            self.assertIn("末班提前", html)
            self.assertIn("08:40:00", html)
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                run("-o", str(out))
            self.assertEqual(err.exception.code, 2)
            self.assertEqual(out.read_text(encoding="utf-8"), html)

    def test_bad_limit(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
            run("--max-gap", "0")
        self.assertEqual(err.exception.code, 2)

    @patch("headway_diff.review.HTTPSConnection")
    def test_no_network_unless_explicit(self, https):
        for fmt in ("md", "html", "json", "svg", "prompt"):
            run("--format", fmt)
        https.assert_not_called()

    @patch.dict(os.environ, {}, clear=True)
    def test_no_key(self):
        with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
            review.explain(compare([0], [0]))

    @patch.dict(os.environ, {"OPENAI_API_KEY": "sample-only"})
    @patch("headway_diff.review.HTTPSConnection")
    def test_ai_sends_aggregates_only(self, https):
        conn = https.return_value
        res = conn.getresponse.return_value
        res.status = 200
        res.read.return_value = json.dumps({
            "status": "completed",
            "output": [{"type": "reasoning"}, {"type": "message",
                        "content": [{"type": "output_text", "text": "Review."}]}],
        }).encode()
        self.assertEqual(run("--format", "ai", "--lang", "zh"), (0, "Review.\n"))
        https.assert_called_once_with("api.openai.com", timeout=60)
        self.assertEqual(conn.request.call_args.args, ("POST", "/v1/responses"))
        body = json.loads(conn.request.call_args.kwargs["body"])
        self.assertFalse(body["store"])
        self.assertEqual(body["input"], run("--format", "prompt", "--lang", "zh")[1])
        for private in ("08:20", "before.csv", "sample-only", "07:00", "08:50"):
            self.assertNotIn(private, body["input"])
        conn.close.assert_called_once()

    @patch.dict(os.environ, {"OPENAI_API_KEY": "sample-only"})
    @patch("headway_diff.review.HTTPSConnection")
    def test_api_errors_never_echo_body(self, https):
        res = https.return_value.getresponse.return_value
        res.status, res.read.return_value = 403, b"sample-only"
        with self.assertRaisesRegex(ValueError, "HTTP 403") as error:
            review.explain(compare([0], [0]))
        self.assertNotIn("sample-only", str(error.exception))
        res.status, res.read.return_value = 200, b'{"status":"completed","output":[]}'
        with self.assertRaisesRegex(ValueError, "no review text"):
            review.explain(compare([0], [0]))
