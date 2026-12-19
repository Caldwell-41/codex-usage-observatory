"""CLI integration in isolated temporary directories, without credentials or user logs."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from test_measurement import jsonl

CLI = Path(__file__).resolve().parents[1] / "observatory.py"


class CLIWorkflow(TestCase):
    def test_read_only_analysis_through_private_and_public_formats(self):
        with TemporaryDirectory() as folder:
            work = Path(folder)
            home = work / "codex"
            area = home / "archived_sessions"
            area.mkdir(parents=True)
            session = area / "test.jsonl"
            original = jsonl()
            session.write_text(original)
            dest = work / "out"

            def cli(*args):
                proc = subprocess.run(
                    [sys.executable, str(CLI), *map(str, args)],
                    cwd=work,
                    env={**os.environ, "CODEX_HOME": str(home), "PYTHONUTF8": "1"},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return proc.stdout

            dates = ["--start", "2025-10-06", "--end", "2025-10-13", "--out", dest]
            cli("export", *dates)
            device = next(dest.glob("device-*.jsonl"))
            output = cli("analyse", *dates, "--include", device)
            self.assertIn("2 target calls across 2 percentage points", output)
            self.assertIn("**99**", output)
            report = next(dest.glob("report-*"))
            self.assertTrue((report / "prolite-weekly.svg").is_file())
            cli(
                "prepare",
                "--out",
                dest,
                "--week",
                "2025-10-06",
                "--only-imports",
                "--include",
                device,
            )
            packet = dest / "candidate-gpt-6.3-astra-2025-10-06.json"
            self.assertEqual(
                packet.read_bytes(), (report / "week-2025-10-06-gpt-6.3-astra.json").read_bytes()
            )
            self.assertNotIn("PRIVATE", packet.read_text())
            self.assertNotIn("sensitive-session", packet.read_text())
            self.assertEqual(json.loads(packet.read_text())["spans"][0]["activity"][0]["calls"], 2)
            self.assertIn("99 weighted", cli("validate", packet))
            self.assertIn("Preview only", cli("submit", packet))
            self.assertEqual(session.read_text(), original)
