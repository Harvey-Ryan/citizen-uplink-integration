"""Run capture_current.py once per profile (Qt reads the screen at start).

    python run_capture.py [<out> [<script> [<profile>,<profile>...]]]
"""
import os
import pathlib
import subprocess
import sys

from profiles import PROFILES

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
out = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "evidence" / "before")
script = sys.argv[2] if len(sys.argv) > 2 else "capture_current.py"
env = dict(os.environ)
if sys.platform != "win32":  # winreg exists only on Windows; see shims/winreg.py
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(HERE / "shims"), env.get("PYTHONPATH")]))
names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(PROFILES)
for name in names:
    r = subprocess.run([sys.executable, str(HERE / script), name, out], env=env,
                       capture_output=True, text=True, timeout=600)
    print(r.stdout.strip() or r.stderr[-2000:])
    if r.returncode:
        print(f"{script} {name} failed with exit code {r.returncode}", file=sys.stderr)
        print(r.stderr[-4000:], file=sys.stderr)
        sys.exit(r.returncode or 1)
    if not (pathlib.Path(out) / name / "manifest.json").exists():
        sys.exit(f"{script} {name} wrote no manifest; see its output above")
