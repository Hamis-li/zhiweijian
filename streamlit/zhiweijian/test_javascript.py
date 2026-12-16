"""Run the public reader tests with the same interpreter as Python's test suite."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


class ReaderJavascriptTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Install Node.js 20+ to run the reader tests")
    def test_reader_and_brief(self):
        node = shutil.which("node")
        version = subprocess.check_output([node, "-p", "process.versions.node"], text=True)
        if int(version.split(".")[0]) < 20:
            self.skipTest("Install Node.js 20+ to run the reader tests")
        result = subprocess.run(
            [node, "--test", "test_brief.cjs", "test_reader.cjs", "test_topic.cjs"],
            cwd=Path(__file__).resolve().parent,
            env={**os.environ, "PYTHON": sys.executable},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            encoding="utf-8", errors="replace", timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
