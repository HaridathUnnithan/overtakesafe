import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import audit_report  # noqa: E402
import routes  # noqa: E402

ROUTE = routes.Route({"route_id": "T", "route_name": "Test"}, None, True)
ARGS = "import argparse,pathlib\np=argparse.ArgumentParser()\n" \
       "for n in ('--route','--data','--out'): p.add_argument(n,required=True)\na=p.parse_args()\n"


class AuditReportTests(unittest.TestCase):
    """Runs a stand-in report script with the same command line as the real one."""

    def run_script(self, body):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        (repo / "report").mkdir()
        (repo / "report" / "make_report.py").write_text(ARGS + body, encoding="utf-8")
        with mock.patch.object(audit_report, "REPO", repo):
            return audit_report.make_pdf(ROUTE)

    def test_returns_the_pdf(self):
        pdf = self.run_script("pathlib.Path(a.out).write_bytes(b'%PDF ' + (a.route + a.data[-14:]).encode())")
        self.assertEqual(pdf, b"%PDF Tsample_results")

    def test_failures_are_explained(self):
        for body, message in (("raise SystemExit('Error: bad file')", "Error: bad file"),
                              ("import not_a_real_package", "pip install -r report/requirements.txt"),
                              ("pass", "without a message")):
            with self.subTest(body), self.assertRaisesRegex(audit_report.ReportError, message):
                self.run_script(body)


if __name__ == "__main__":
    unittest.main()
