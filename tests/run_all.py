"""Run every test, one after the other, and say which failed.  Run: python3 tests/run_all.py  (a few minutes)"""
import subprocess
import sys
import time
from pathlib import Path

failed = []
for test in sorted(Path(__file__).resolve().parent.glob("*_test.py")):
    t = time.time()
    r = subprocess.run([sys.executable, str(test)], capture_output=True, text=True)
    lines = r.stdout.splitlines()
    passed, bad = sum(x.startswith("PASS") for x in lines), [x for x in lines if x.startswith("FAIL")]
    print(f"{test.stem:20} {passed:3} passed, {len(bad)} failed  ({time.time() - t:.0f} s)", flush=True)
    if r.returncode or bad:
        failed.append(test.stem)
        said = [x for x in r.stderr.splitlines() if not x.startswith("This plugin does not support")]   # Qt, off screen
        print("\n".join("   " + x for x in bad + said[-8:]), flush=True)
print("ALL PASS" if not failed else "FAILED: " + ", ".join(failed))
sys.exit(1 if failed else 0)
