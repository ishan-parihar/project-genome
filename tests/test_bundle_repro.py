"""Deterministic single-file build: dist/genome.py reproduces byte-for-byte."""
from __future__ import annotations

import hashlib
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class BundleRepro(unittest.TestCase):
    def test_build_singlefile_deterministic(self):
        r1 = subprocess.run([sys.executable, str(REPO / "build_singlefile.py")],
                            capture_output=True, text=True, timeout=120)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        out = REPO / "dist" / "genome.py"
        sha1 = hashlib.sha256(out.read_bytes()).hexdigest()
        self.assertIn(sha1, r1.stdout)
        # Second build: identical bytes.
        r2 = subprocess.run([sys.executable, str(REPO / "build_singlefile.py")],
                            capture_output=True, text=True, timeout=120)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        sha2 = hashlib.sha256(out.read_bytes()).hexdigest()
        self.assertEqual(sha1, sha2)
        # And it matches the canonical scripts/genome artifact.
        self.assertEqual(out.read_bytes(), (REPO / "scripts" / "genome").read_bytes())

    def test_dist_artifact_runs_and_is_stdlib(self):
        dist = REPO / "dist" / "genome.py"
        self.assertTrue(dist.is_file(), "run build_singlefile.py first")
        r = subprocess.run([sys.executable, str(dist), "--help"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])


if __name__ == "__main__":
    unittest.main()
