"""Make the PDF audit report by running report/make_report.py (no Streamlit in here)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from routes import REPO, RESULTS_DIR, SAMPLE_DIR

SCRIPT = REPO / "report" / "make_report.py"
TIMEOUT_S = 180


class ReportError(RuntimeError):
    """The report script did not produce a PDF. The message is fit to show."""


def is_available():
    return SCRIPT.exists()


def make_pdf(route):
    """Run the report script for this route and return the PDF as bytes."""
    folder = SAMPLE_DIR if route.is_sample else RESULTS_DIR
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "audit.pdf"
        command = [sys.executable, "-m", "report.make_report",
                   "--route", route.id, "--data", str(folder), "--out", str(out)]
        if not route.is_sample:
            command.append("--basemap")     # the script falls back to a plain background when offline
        try:
            run = subprocess.run(command, cwd=REPO, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=TIMEOUT_S, env=os.environ | {"PYTHONUTF8": "1"})
        except subprocess.TimeoutExpired:
            raise ReportError(f"The report took longer than {TIMEOUT_S} seconds.") from None
        if run.returncode or not out.exists():
            raise ReportError(_explain(run.stderr))
        return out.read_bytes()


def _explain(stderr):
    last = (stderr.strip().splitlines() or ["The report script stopped without a message."])[-1]
    if "ModuleNotFoundError" in last:
        return f"{last}. Run `pip install -r report/requirements.txt`, then try again."
    return last
