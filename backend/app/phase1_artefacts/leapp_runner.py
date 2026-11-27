"""Run ALEAPP (Android) / iLEAPP (iOS) against an extraction and collect their output.

ALEAPP / iLEAPP are not pip packages. Clone them and point the environment at them:

    git clone https://github.com/abrignoni/ALEAPP.git   -> export ALEAPP_PATH=/path/to/ALEAPP/aleapp.py
    git clone https://github.com/abrignoni/iLEAPP.git   -> export ILEAPP_PATH=/path/to/iLEAPP/ileapp.py

The LEAPPs write an HTML report (and, in recent versions, a LAVA-compatible output). The
platform serves that folder statically so the dashboard can link to it.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


class LeappNotConfigured(RuntimeError):
    pass


def run_leapp(platform: str, input_path: str | Path, output_dir: str | Path, input_type: str = "fs",
              timeout: int = 3600) -> Path:
    env_var = {"android": "ALEAPP_PATH", "ios": "ILEAPP_PATH"}[platform]
    script = os.environ.get(env_var)
    if not script or not Path(script).exists():
        raise LeappNotConfigured(f"Set {env_var} to the {'aleapp.py' if platform == 'android' else 'ileapp.py'} script path.")
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, script, "-t", input_type, "-i", str(input_path), "-o", str(output_dir)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"LEAPP failed ({proc.returncode}): {proc.stderr[-800:]}")
    return Path(output_dir)
