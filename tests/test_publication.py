"""Exercise the Actions publisher against a local bare remote with synthetic data."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from test_rolling import period
from usage.community import summary
from usage.data import encode, path_for
from usage.gallery import artifacts

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "refs/heads/community-charts"


class Publication(TestCase):
    def test_empty_gallery_matches_the_reviewed_example(self):
        reference = Path(__file__).parent / "example-gallery"
        expected = {p.name: p.read_text(encoding="utf-8") for p in reference.iterdir()}
        self.assertEqual(artifacts(summary({})), expected)

    @skipUnless(os.name == "posix", "GitHub publishes on a Linux runner")
    def test_only_verified_current_media_reaches_the_chart_branch(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            origin = root / "origin.git"
            source = root / "source"

            def git(*args, cwd=source):
                return subprocess.check_output(
                    ["git", *args], cwd=cwd, text=True, stderr=subprocess.PIPE
                ).strip()

            git("init", "--bare", "-q", origin, cwd=root)
            git("init", "-q", "-b", "main", source, cwd=root)
            git("config", "user.name", "Synthetic")
            git("config", "user.email", "example@example.invalid")
            git("config", "commit.gpgsign", "false")
            git("remote", "add", "origin", origin)
            (source / "observatory.py").write_bytes((ROOT / "observatory.py").read_bytes())

            def commit():
                git("add", ".")
                git("commit", "-qm", "Test input")
                git("push", "-q", "origin", "main")
                return git("rev-parse", "HEAD")

            def run(name, revision, *, success=True):
                checkout = root / name
                git("clone", "-q", "-b", "main", origin, checkout)
                git("checkout", "-q", "--detach", revision, cwd=checkout)
                result = subprocess.run(
                    ["bash", ROOT / ".github/publish-charts.sh"],
                    cwd=checkout,
                    env={**os.environ, "GITHUB_SHA": revision, "PYTHONPATH": str(ROOT)},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode == 0, success, result.stderr)
                return git("rev-parse", BRANCH, cwd=origin)

            initial = commit()
            example = run("initial", initial)
            self.assertEqual(run("repeat", initial), example)
            doc = period()
            path = source / path_for(doc, 42)
            path.parent.mkdir(parents=True)
            path.write_bytes(encode(doc))
            merged = commit()
            live = run("publish", merged)
            self.assertNotEqual(live, example)
            self.assertEqual(git("rev-parse", live + "^", cwd=origin), example)
            self.assertIn(merged, git("log", "-1", "--format=%s", live, cwd=origin))
            files = git("ls-tree", "-r", "--name-only", live, cwd=origin).splitlines()
            self.assertEqual(set(files), set(artifacts(summary({}))))
            table = git("show", live + ":README.md", cwd=origin)
            self.assertIn("Daily history", table)
            self.assertNotIn("worked example", table)
            self.assertEqual(run("delayed", initial), live)
            self.assertEqual(git("rev-parse", "main", cwd=origin), merged)
            path.write_text("{}")
            self.assertEqual(run("invalid", commit(), success=False), live)
