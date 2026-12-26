"""Verify a local checkout or extracted project ZIP, one command at a time."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.check_rebuild import preflight

PAGES = ("manual", "branch", "drift", "index")


def run(program, *args, capture=False):
    if (ROOT / "STOP_REQUESTED").exists():
        raise SystemExit("Verification stopped by STOP_REQUESTED before the next command.")
    if program == "python":
        command = [sys.executable, "-B"]
    else:
        node = shutil.which("node")
        if node is None:
            raise ValueError("Node.js is required for page checks. For Python checks use --python-only.")
        command = [node, "--single-threaded"]
    print("\n>", program, *args, flush=True)
    started = perf_counter()
    result = subprocess.run([*command, *args], cwd=ROOT, stdout=subprocess.PIPE if capture else None,
                            text=True, encoding="utf-8", check=False)
    if capture:
        print(result.stdout, end="", flush=True)
    if result.returncode:
        raise SystemExit(f"Failed with exit code {result.returncode}: {program} {' '.join(args)}")
    print(f"OK in {perf_counter() - started:.2f}s", flush=True)
    return result.stdout


def fixture_directory(root: Path, output: str) -> Path:
    """Only use the fresh directory announced by this invocation of the test."""
    matches = re.findall(r"^Node test fixtures: (.+)$", output, re.MULTILINE)
    if len(matches) == 1 and re.fullmatch(r"\.local[/\\]trace-check-[A-Za-z0-9_-]+", matches[0]):
        directory = root / matches[0]
        if directory.is_dir() and directory.resolve() == directory and directory.parent == root / ".local":
            return directory
    raise ValueError("Expected exactly one local trace directory from check_bindings.js.")


def check_browser_files(full: bool):
    run("python", "tools/check_engine.py")
    run("node", "tests/check_acceptance.js")
    output = run("node", "tests/check_bindings.js", "--save-traces", capture=True)
    fixtures = fixture_directory(ROOT, output).relative_to(ROOT)
    for layout, step, action in (("short", "2", "N"), ("medium", "7", "S")):
        files = [str(fixtures / f"trace-{layout}-{role}.json") for role in ("original", "suffix", "plan")]
        run("python", "tools/check_traces.py", *files, "--step", step, "--action", action)
    for name in ("json_inputs", "fingerprints"):
        run("node", f"tests/check_{name}.js", str(fixtures))
    for name in ("report_analysis", "retest", "saved_reports"):
        run("node", f"tests/check_{name}.js", str(fixtures / "simulated-acceptance"))
    run("node", "tests/check_graph_reuse.js")
    if full:
        for page in PAGES:
            run("node", "tests/check_bindings.js", f"--review-page={page}")
    print("Page checks used test doubles and local files. Native browser UI was not exercised.")


def check(*, python_only: bool, full: bool):
    if full:
        preflight()
    if not python_only:
        run("node", "--version")
    run("python", "tools/verify_lock.py")
    run("python", "-m", "unittest", "discover")
    run("python", "run.py", "smoke")
    run("python", "tools/recovery_check.py")
    run("python", "tools/check_release.py")
    if full:
        run("python", "tools/check_rebuild.py")
    if not python_only:
        check_browser_files(full)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-only", action="store_true", help="omit Node.js and the JS mirror checks")
    parser.add_argument("--full", action="store_true",
                        help="also regenerate all reports with the study Python version and review every fork")
    args = parser.parse_args()
    for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                     "NUMEXPR_NUM_THREADS", "UV_THREADPOOL_SIZE"):
        os.environ[variable] = "1"
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    started = perf_counter()
    print(f"Python {sys.version.split()[0]} | local records | one CPU thread", flush=True)
    try:
        check(python_only=args.python_only, full=args.full)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    label = "Full" if args.full else "Standard"
    scope = "Python only" if args.python_only else "Python + Node.js"
    print(f"\n{label} verification passed ({scope}) in {perf_counter() - started:.2f}s.")


if __name__ == "__main__":
    main()
