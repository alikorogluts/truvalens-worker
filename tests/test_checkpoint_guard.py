import unittest
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


class CheckpointGuard(unittest.TestCase):
    def test_refuse_mismatch_and_duplicate_inputs_before_inference(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "a"
            file.write_bytes(b"first")
            other = file.with_name("b")
            other.write_bytes(b"other")
            for reference, expected in [(other, "weights differ"), (file, "same image")]:
                with self.subTest(expected=expected):
                    run = subprocess.run(
                        [sys.executable, str(Path(__file__).resolve().parents[1] / "check_checkpoint.py"),
                         "--weights", file, "--reference", reference,
                         "--real", other, "--fake", other],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(run.returncode, 2)
                    self.assertIn(expected, run.stderr)
