import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class TestSetup(unittest.TestCase):
    def test_user_registration(self):
        cli = Path(__file__).resolve().parents[1] / "bin/quota-steer"
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "codex"
            stub.write_text('#!/bin/sh\necho "$@" >> "$HOME/log"\n')
            stub.chmod(0o755)
            env = dict(os.environ, HOME=tmp, PATH=tmp+":"+os.environ["PATH"])
            env.pop("SUDO_UID", None)
            for opts in [[], ["--remove"]]:
                subprocess.run([cli,"setup",*opts],env=env,check=True,capture_output=True)
            self.assertEqual((Path(tmp)/"log").read_text().splitlines(), [
                "plugin marketplace add "+str(cli.parents[1]),
                "plugin add quota-steer@quota-steer-local",
                "plugin remove quota-steer@quota-steer-local",
                "plugin marketplace remove quota-steer-local",
            ])
