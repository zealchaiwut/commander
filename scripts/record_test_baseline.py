#!/usr/bin/env python3
"""Record the test baseline a merge is checked against (issue #2316).

Usage:
    python3 scripts/record_test_baseline.py --repo zealchaiwut/viral-radar
    python3 scripts/record_test_baseline.py --repo owner/repo --ref develop
    python3 scripts/record_test_baseline.py --repo owner/repo --dry-run

Runs the suite on `--ref` (default: develop) and writes the resulting failure
and error counts, plus the failing- and erroring-test ids, to
`.commander/baselines/<owner>-<repo>.json`. pytest reports errors as a category
of their own — a broken fixture turns tests into `ERROR`, not `FAILED` — so a
baseline that records only failures leaves that whole class of breakage outside
the merge gate (issue #2336).

Baselines are deliberately explicit. `finish_feature.py` never infers one from
the branch being merged — a branch that set its own baseline would always pass.

Real baselines are not green: Commander's develop measured 2442 failed / 6999
passed / 363 skipped on 2026-08-20 (bare worktree, `tests/ -q`), and
viral-radar's develop measured 75 failed / 954 passed. The point is to pin what
is already broken so that only *new* breakage blocks a merge.

Measure where the check measures. `finish_feature.py` runs the suite in a bare
`git worktree`, which has no `node_modules/`, `.env` or `venv/`; this script runs
wherever you point `--repo-root`. Develop measures 2377 in the uat clone and 2442
in a worktree, so recording from a working clone injects ~65 phantom failures into
every comparison (#2329). Pass `--repo-root <worktree>`.
"""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent
REPO_ROOT = SCRIPTS_DIR.parent

sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "apps" / "dashboard"))

from services.sprint_manager.merge_baseline import (  # noqa: E402
    Baseline,
    baseline_path,
    collection_failed,
    measurement_is_empty,
    parse_errored_test_ids,
    parse_failed_test_ids,
    save_baseline,
)
from services.sprint_manager.suite_health_gate import _parse_pytest_output  # noqa: E402


def _git_describe_ref(root: Path) -> str:
    """The branch (or short SHA when detached) actually checked out in `root`."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(root), capture_output=True, text=True, timeout=15,
        )
        name = (proc.stdout or "").strip()
        if proc.returncode != 0 or not name:
            return ""
        if name != "HEAD":
            return name
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(root), capture_output=True, text=True, timeout=15,
        )
        return (proc.stdout or "").strip()
    except Exception:
        return ""


def _git_out(root: Path, *args: str) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=str(root), capture_output=True, text=True, timeout=60,
        )
    except Exception as exc:
        return False, str(exc)
    return proc.returncode == 0, (proc.stdout or "").strip()


def dirty_paths(root: Path) -> list[str]:
    """Paths with uncommitted changes or untracked files under `root` (issue #2405).

    A dirty clone mixes environment-dependent failures into the baseline, which
    then leak into every merge comparison. `.commander/baselines/` is ignored
    because recording writes there.
    """
    ok, inside = _git_out(root, "rev-parse", "--is-inside-work-tree")
    if not ok or inside != "true":
        return []  # not a git work tree: nothing to compare against
    ok, out = _git_out(root, "status", "--porcelain")
    if not ok:
        return ["<git status failed>"]
    lines = [ln for ln in out.splitlines() if ln.strip()]
    return [ln for ln in lines if ".commander/baselines/" not in ln]


def _head_sha(root: Path) -> str:
    ok, out = _git_out(root, "rev-parse", "HEAD")
    return out if ok else ""


def main() -> None:
    p = argparse.ArgumentParser(
        description="Record the test baseline used by the merge check.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--repo", required=True, help="owner/repo this baseline belongs to")
    p.add_argument("--ref", default="develop", help="git ref to measure (default: develop)")
    p.add_argument(
        "--pytest-args",
        default=os.environ.get("COMMANDER_BASELINE_PYTEST_ARGS", 'tests/ -q -m "not live_http"'),
        help=(
            "arguments passed to pytest "
            "(default: 'tests/ -q -m \"not live_http\"'). "
            "The live_http marker is applied by conftest.py to all files in "
            "tests/.live-http-allowlist. Excluding them makes baseline counts "
            "deterministic across consecutive runs of the same ref (issue #2339). "
            "Both this script and finish_feature.py must use the same scope."
        ),
    )
    p.add_argument(
        "--timeout",
        type=int,
        default=int(os.environ.get("COMMANDER_BASELINE_TIMEOUT", "2400")),
        help="seconds before giving up (default: COMMANDER_BASELINE_TIMEOUT or "
        "2400 — the real suite takes ~22 min)",
    )
    p.add_argument(
        "--force-path",
        action="store_true",
        help="write even when the output directory differs from the one the "
        "sprint-PR gate reads (issue #2952)",
    )
    p.add_argument("--repo-root", default=None, help="repo to run the suite in (default: cwd)")
    p.add_argument(
        "--worktree",
        action="store_true",
        help="measure --ref in a throwaway detached git worktree (always clean) "
             "instead of --repo-root/cwd",
    )
    p.add_argument(
        "--python",
        default=None,
        help="interpreter to run the suite with (default: this one). Use the "
        "target project's venv python for non-commander repos — the sprint-PR "
        "gate resolves the same interpreter",
    )
    p.add_argument(
        "--commander-dir",
        default=None,
        help="the .commander dir to write the baseline into (default: the one "
        "the sprint-PR gate reads, via discover_commander_dir from the target "
        "clone). Overrides discovery; a path that differs from the gate's "
        "needs --force-path",
    )
    p.add_argument("--dry-run", action="store_true", help="measure and print, write nothing")
    args = p.parse_args()

    run_root = Path(args.repo_root) if args.repo_root else Path.cwd()

    if args.worktree:
        import tempfile

        tmp = tempfile.mkdtemp(prefix="commander-record-baseline-")
        wt = Path(tmp) / "wt"
        ok, out = _git_out(run_root, "worktree", "add", "--detach", str(wt), args.ref)
        if not ok:
            import shutil

            shutil.rmtree(tmp, ignore_errors=True)
            print(f"ERROR: could not create worktree for {args.ref}: {out}", file=sys.stderr)
            sys.exit(1)
        try:
            _record(args, wt, label_ref=args.ref, gate_root=run_root)
        finally:
            import shutil

            _git_out(run_root, "worktree", "remove", "--force", str(wt))
            shutil.rmtree(tmp, ignore_errors=True)
        return

    dirty = dirty_paths(run_root)
    if dirty:
        print(
            f"ERROR: {run_root} has uncommitted changes — a baseline recorded from a "
            f"dirty tree mixes environment-dependent failures into the merge gate "
            f"(issue #2405). Commit/stash them, or pass --worktree to measure "
            f"{args.ref} in a throwaway worktree.\n  " + "\n  ".join(dirty[:10]),
            file=sys.stderr,
        )
        sys.exit(1)
    _record(args, run_root, gate_root=run_root)


def gate_commander_dir(root: Path) -> Path:
    """The .commander dir the sprint-PR gate reads baselines from (issue #2952).

    The gate calls ``discover_commander_dir(cwd)`` with cwd = the project clone;
    the recorder must resolve the same way from the clone it targets.
    """
    from services.sprint_manager.commander_paths import discover_commander_dir

    return discover_commander_dir(Path(root).expanduser().resolve())


def resolve_output_dir(args, gate_root: Path) -> tuple[Path, Path]:
    """Return (dir to write, dir the gate reads)."""
    gate_dir = gate_commander_dir(gate_root)
    if args.commander_dir:
        return Path(args.commander_dir).expanduser(), gate_dir
    return gate_dir, gate_dir


def _record(
    args, run_root: Path, label_ref: str | None = None, gate_root: Path | None = None
) -> None:

    # `--ref` is a label, not a checkout: this script measures whatever is in
    # run_root. Recording the claimed ref rather than the measured one produced a
    # baseline stamped `develop` that was actually measured on a feature branch —
    # precisely the "a branch sets its own baseline" case merge_baseline.py warns
    # about. Record what was really measured, and say so when they differ.
    measured_ref = label_ref or _git_describe_ref(run_root) or args.ref
    if measured_ref != args.ref:
        print(
            f"NOTE: --ref says {args.ref!r} but {run_root} is on {measured_ref!r}. "
            f"This script measures the working tree, it does not check out --ref. "
            f"Recording the measured ref.",
            file=sys.stderr,
        )

    print(f"Measuring {args.repo} @ {measured_ref} in {run_root}…")

    # Process-group kill on timeout so nested pytest grandchildren cannot
    # survive as PPID-1 orphans (issue #2345).
    from services.sprint_manager.pytest_runner import run_pytest

    try:
        proc = run_pytest(
            shlex.split(args.pytest_args),
            cwd=run_root,
            timeout=args.timeout,
            python=args.python,
        )
    except subprocess.TimeoutExpired:
        print(
            f"ERROR: suite exceeded {args.timeout}s. Scope it with --pytest-args "
            "or raise --timeout; a baseline recorded from a partial run would be wrong.",
            file=sys.stderr,
        )
        sys.exit(1)

    output = (proc.stdout or "") + (proc.stderr or "")
    counts = _parse_pytest_output(output)
    passed, failed, skipped, errors = (
        counts.passed, counts.failed, counts.skipped, counts.errors
    )
    failed_ids = parse_failed_test_ids(output)
    error_ids = parse_errored_test_ids(output)

    # A baseline recorded from a suite that never ran is worse than no baseline:
    # `finish_feature.py` measures the branch the same way, also gets zero, and
    # the delta check compares 0 to 0 and passes every merge. Refuse to write one
    # (issue #2331).
    # The count of executed tests is the gate. `collection_failed` only sharpens
    # the message: matching pytest's phrases in free text cannot distinguish the
    # suite's own status line from the same words inside a captured traceback,
    # and commander's suite contains tests that run pytest and assert on its
    # output (issue #2331).
    if measurement_is_empty(passed, failed):
        if collection_failed(output):
            print(
                "ERROR: pytest aborted during collection — no tests ran, so there "
                "is nothing to record. Fix the collection errors below and re-run.\n",
                file=sys.stderr,
            )
            for line in output.splitlines():
                if line.startswith("ERROR collecting") or line.startswith("ERROR "):
                    print(f"  {line}", file=sys.stderr)
        else:
            print(
                f"ERROR: the suite executed no tests (passed={passed} failed={failed} "
                f"skipped={skipped}). A baseline of zero would make the merge check "
                f"inert. Check --pytest-args ({args.pytest_args!r}) selects real tests.",
                file=sys.stderr,
            )
        sys.exit(1)

    if failed and not failed_ids:
        print(
            "WARNING: the summary reports failures but no FAILED lines were parsed. "
            "The baseline will fall back to count-only comparison, which cannot "
            "detect a fixed-one/broke-one swap.",
            file=sys.stderr,
        )

    if errors and not error_ids:
        print(
            "WARNING: the summary reports errors but no ERROR lines were parsed. "
            "The baseline will fall back to count-only comparison for errors, "
            "which cannot detect a fixed-one/broke-one swap.",
            file=sys.stderr,
        )

    print(f"  passed={passed} failed={failed} skipped={skipped} errors={errors}")
    print(f"  failing test ids captured: {len(failed_ids)}")
    print(f"  erroring test ids captured: {len(error_ids)}")

    baseline = Baseline(
        project=args.repo,
        failed=failed,
        passed=passed,
        skipped=skipped,
        errored=errors,
        failed_test_ids=failed_ids,
        errored_test_ids=error_ids,
        recorded_at=datetime.now(timezone.utc).isoformat(),
        recorded_from_ref=measured_ref,
        recorded_from_sha=_head_sha(run_root),
        pytest_args=args.pytest_args,
    )

    _cdir, _gate_dir = resolve_output_dir(args, gate_root or run_root)
    out_path = baseline_path(args.repo, _cdir).resolve()
    gate_path = baseline_path(args.repo, _gate_dir).resolve()

    if out_path != gate_path and not args.force_path:
        print(
            f"ERROR: would write {out_path} but the sprint-PR gate reads "
            f"{gate_path}. A baseline written elsewhere is silently ignored "
            f"(issue #2952). Drop --commander-dir, or pass --force-path.",
            file=sys.stderr,
        )
        sys.exit(2)

    if args.dry_run:
        print("\n--dry-run: nothing written. Would write to:")
        print(f"  {out_path}")
        return

    path = save_baseline(baseline, _cdir)
    print(f"\nWrote baseline to {Path(path).resolve()}")


if __name__ == "__main__":
    main()
