"""Verify a local checkout or extracted project ZIP, one command at a time."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.check_rebuild import preflight
from tools.distribution import PAGES as OFFLINE_PAGES
from tools.milestone import listed

PAGES = ("manual", "branch", "drift", "index")


def run(program, *args, capture=False, cwd=None):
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
    result = subprocess.run([*command, *args], cwd=cwd or ROOT, stdout=subprocess.PIPE if capture else None,
                            text=True, encoding="utf-8", check=False)
    if capture:
        print(result.stdout, end="", flush=True)
    if result.returncode:
        raise SystemExit(f"Failed with exit code {result.returncode}: {program} {' '.join(args)}")
    print(f"OK in {perf_counter() - started:.2f}s", flush=True)
    return result.stdout


def check_manual_pages(root):
    from tools.check_engine import payload
    page = root / "report/index.html"
    if (root / "runs").exists() or page.read_bytes() != (root / "report/manual.html").read_bytes():
        raise ValueError("Expected a fresh manual index without training records.")
    data = payload(page)
    if data["study"] is not None or [c["id"] for c in data["cases"]] != ["wrong", "detour", "equal"]:
        raise ValueError("Expected exactly three hand-authored examples.")


def demo(*, python_only):
    """Exercise the first launch without inheriting the supplied reports or runs."""
    scratch = ROOT / ".local"
    scratch.mkdir(exist_ok=True)
    if scratch.resolve() != scratch:
        raise ValueError("Expected a scratch directory inside the project.")
    with TemporaryDirectory(dir=scratch, prefix="source-demo-") as tmp:
        folder = Path(tmp).resolve()
        if folder.parent != scratch:
            raise ValueError("Unexpected temporary source directory.")
        for source in listed():
            relative = source.relative_to(ROOT)
            if relative.parts[0] not in {"config", "lab", "tests", "tools", "web", "run.py"}:
                continue
            path = folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, path)
        run("python", "run.py", "demo", cwd=folder)
        run("python", "run.py", "report", cwd=folder)
        check_manual_pages(folder)
        from lab import quota_view, replication_view, screen_view, write_view
        stored = (folder / "report/write.html").read_bytes()
        if stored != write_view.page(write_view.payload(folder),folder).encode("utf-8"):
            raise ValueError("Source-only four-cell comparison differs from the portable data.")
        reader = (folder / "report" / replication_view.REPORT).read_bytes()
        if reader != replication_view.page(replication_view.payload(folder),folder).encode("utf-8"):
            raise ValueError("Source-only timelines differ from the compact evidence.")
        audits = (folder / "report" / screen_view.REPORT).read_bytes()
        if audits != screen_view.page(screen_view.payload(folder),folder).encode("utf-8"):
            raise ValueError("Source-only audit decisions or outcomes differ from the portable evidence.")
        if quota_view.REPORT in OFFLINE_PAGES:
            for key, content in quota_view.materials(quota_view.payload(folder), folder).items():
                if (folder / "report" / key).read_bytes() != content.encode("utf-8"):
                    raise ValueError("Source-only quota asset differs from the portable evidence: "+key)
        if not python_only:
            run("python", "tools/check_engine.py", cwd=folder)
            run("node", "tests/check_bindings.js", cwd=folder)
            run("node", "tests/check_write_view.js", cwd=folder)
            run("node", "tests/check_replication.js", cwd=folder)
            run("node", "tests/check_screen_sheet.js", cwd=folder)
            run("node", "tests/check_screen_review.js", cwd=folder)
            if quota_view.REPORT in OFFLINE_PAGES:
                run("node", "tests/check_quota_view.js", cwd=folder)
    print("Source-only startup passed. Manual cases and comparison pages need no raw runs.")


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
    run("node", "tests/check_write_view.js")
    run("node", "tests/check_replication.js")
    run("node", "tests/check_screen_sheet.js")
    run("node", "tests/check_screen_review.js", "--links")
    run("python", "tools/check_screen_browser.py")
    run("python", "tools/check_quota_display.py")
    run("python", "tools/check_quota_bootstrap.py", *(["--full"] if full else []))
    run("python", "-I", "-S", "tools/check_quota_runtime.py")
    if full:
        run("python", "-I", "-S", "tools/check_screen_mirror.py")
    if "quota.html" in OFFLINE_PAGES:
        run("node", "tests/check_quota_queue.js")
        run("node", "tests/check_quota_view.js")
        if full:
            run("python", "-I", "-S", "tools/check_quota_mirror.py")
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


def check_quota(full: bool):
    """Use only portable records. Keep fresh training and private raw verification separate."""
    run("python", "tools/quota_ready.py")
    run("python", "-I", "-S", "tools/check_quota_registration.py")
    run("python", "-I", "-S", "tools/check_quota_development.py")
    run("python", "tools/check_quota_blind.py", *(["--all-history"] if full else []))
    if "quota.html" not in OFFLINE_PAGES:
        return
    run("python", "-I", "-S", "tools/check_quota_math.py", *([] if full else ["--quick"]))
    run("python", "-I", "-S", "tools/check_quota_supplements.py")
    run("python", "tools/quota_tables.py")
    if full:
        run("python", "tools/quota_sheet.py")
        run("python", "-I", "-S", "tools/check_quota_mask.py")
        run("python", "tools/quota_analyze.py", "--quick")
        run("python", "tools/quota_robustness.py")
        run("python", "tools/quota_opportunities.py")
        run("python", "tools/quota_extremes.py")


def check(*, python_only: bool, full: bool):
    if full:
        preflight()
    if not python_only:
        run("node", "--version")
    run("python", "tools/verify_lock.py")
    run("python", "-m", "unittest", "discover")
    run("python", "tools/audit_replication.py", *([] if full else ["--quick"]))
    run("python", "tools/replication_components.py")
    run("python", "tools/replication_screening.py", *([] if full else ["--quick"]))
    run("python", "tools/check_screen_registration.py")
    run("python", "tools/check_screen_continuity.py")
    run("python", "tools/check_screen_prefix.py")
    run("python", "-I", "-S", "tools/check_screen_math.py")
    run("python", "tools/screen_results.py", *(["--full"] if full else []))
    run("python", "tools/screen_checks.py")
    run("python", "tools/check_screen_memo.py")
    run("python", "tools/check_screen_ties.py")
    run("python", "tools/screen_tables.py")
    run("python", "tools/screen_omissions.py")
    run("python", "-I", "-S", "tools/check_screen_resolution.py")
    run("python", "tools/check_screen_work.py")
    run("python", "tools/screen_menus.py")
    if full:
        run("python", "tools/screen_resolution.py")
        run("python", "tools/replication_summary.py")
        run("python", "tools/replication_lattice.py")
    check_quota(full)
    demo(python_only=python_only)
    run("python", "run.py", "smoke")
    run("python", "tools/recovery_check.py")
    run("python", "tools/distribution.py", "--check")
    run("python", "tools/check_release.py")
    run("python", "tools/check_pairs.py", *([] if python_only else ["--with-node"]))
    if full:
        run("python", "tools/check_rebuild.py")
    if not python_only:
        check_browser_files(full)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-only", action="store_true", help="omit Node.js and the JS mirror checks")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="only check a clean startup without saved records")
    mode.add_argument("--full", action="store_true",
                      help="also regenerate all reports with the study Python version and review every fork")
    args = parser.parse_args()
    for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                     "NUMEXPR_NUM_THREADS", "UV_THREADPOOL_SIZE"):
        os.environ[variable] = "1"
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    if (ROOT / "STOP_REQUESTED").exists():
        raise SystemExit("Verification stopped by STOP_REQUESTED.")
    if not args.demo and not (ROOT / "runs/008/parameters.json").is_file():
        parser.error("Study records missing. Use --demo for a source-only check or extract the full project ZIP.")
    started = perf_counter()
    source = "source only" if args.demo else "local records"
    print(f"Python {sys.version.split()[0]} | {source} | one CPU thread", flush=True)
    try:
        if args.demo:
            demo(python_only=args.python_only)
        else:
            check(python_only=args.python_only, full=args.full)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    label = "Demo" if args.demo else "Full" if args.full else "Standard"
    scope = "Python only" if args.python_only else "Python + Node.js"
    print(f"\n{label} verification passed ({scope}) in {perf_counter() - started:.2f}s.")


if __name__ == "__main__":
    main()
