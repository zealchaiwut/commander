"""Record a test baseline from develop without a human (issue #3083).

The sprint-end check used to refuse any sprint whose project had no recorded
baseline, which failed every perf-coach run on old, unrelated failures. Two
callers now record one:

* the sprint-end gate, when none exists (``record_baseline_from_ref``);
* the sprint-merge path, after a merge into develop, but only when no sprint
  in that project is running (``schedule_post_merge_baseline``) so the suite
  does not compete with live agents for CPU.
"""
from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

from services.sprint_manager.merge_baseline import (
    Baseline,
    collection_failed,
    measurement_is_empty,
    parse_errored_test_ids,
    parse_failed_test_ids,
    save_baseline,
)

log = logging.getLogger(__name__)

DEFAULT_PYTEST_ARGS = 'tests/ -q -m "not live_http"'
_record_lock = threading.Lock()


def record_baseline_from_ref(
    *, repo: str, cwd: Path, commander_dir: Path, ref: str = "develop",
    pytest_args: Optional[str] = None, python: Optional[str] = None,
    timeout: Optional[int] = None,
) -> tuple[Optional[Baseline], str]:
    """Measure ``origin/<ref>`` in a throwaway worktree and save the baseline.

    Returns ``(baseline, message)``; ``baseline`` is None when nothing was
    written (empty run, timeout, worktree failure) — a baseline of zero tests
    would make every later check pass, so it is never saved.
    """
    from services.sprint_manager.pytest_runner import run_pytest
    from services.sprint_manager.suite_health_gate import _parse_pytest_output

    args = pytest_args or os.environ.get("COMMANDER_BASELINE_PYTEST_ARGS", DEFAULT_PYTEST_ARGS)
    timeout = timeout or int(os.environ.get("COMMANDER_BASELINE_TIMEOUT", "2400"))
    tmpdir = tempfile.mkdtemp(prefix="commander-baseline-")
    wt = str(Path(tmpdir) / "wt")
    try:
        subprocess.run(["git", "fetch", "origin", ref], cwd=str(cwd),
                       capture_output=True, text=True, timeout=120)
        add = subprocess.run(["git", "worktree", "add", "--detach", wt, f"origin/{ref}"],
                             cwd=str(cwd), capture_output=True, text=True, timeout=120)
        if add.returncode != 0:
            return None, f"could not create worktree for origin/{ref}: {(add.stderr or add.stdout).strip()[:300]}"
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True,
                             text=True, timeout=30).stdout.strip()
        try:
            kw = {"python": python} if python else {}
            proc = run_pytest(shlex.split(args), cwd=wt, timeout=timeout, **kw)
        except subprocess.TimeoutExpired:
            return None, f"baseline run on {ref} timed out after {timeout}s"
        out = (proc.stdout or "") + (proc.stderr or "")
        counts = _parse_pytest_output(out)
        if measurement_is_empty(counts.passed, counts.failed):
            why = "pytest aborted during collection" if collection_failed(out) else "no tests ran"
            return None, f"baseline run on {ref} not saved: {why}"
        baseline = Baseline(
            project=repo, failed=counts.failed, passed=counts.passed,
            skipped=counts.skipped, errored=counts.errors,
            failed_test_ids=parse_failed_test_ids(out),
            errored_test_ids=parse_errored_test_ids(out),
            recorded_from_ref=ref, recorded_from_sha=sha, pytest_args=args,
        )
        path = save_baseline(baseline, commander_dir)
        return baseline, f"recorded baseline for {repo} from {ref}@{sha[:8]}: {counts.failed} failing, {counts.passed} passing ({path})"
    finally:
        try:
            subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=str(cwd),
                           capture_output=True, text=True, timeout=60)
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(tmpdir, ignore_errors=True)


def sprint_running(repo: str, project_root: Path) -> bool:
    """True when a dispatch run for ``repo`` is queued or running."""
    from services.sprint_manager.dispatch_runner import list_dispatch_runs

    try:
        return bool(list_dispatch_runs(project_root, repo=repo))
    except Exception:  # noqa: BLE001
        return True  # unknown -> do not start a suite next to live agents


def schedule_post_merge_baseline(
    *, repo: str, project_root: Path, commander_dir: Path,
    running_fn: Callable[[str, Path], bool] = sprint_running,
    record_fn: Callable[..., tuple[Optional[Baseline], str]] = record_baseline_from_ref,
    background: bool = True,
) -> bool:
    """Re-record the baseline after a merge into develop; skipped while a sprint runs.

    Returns True when a recording was started. Reuses the previous baseline's
    pytest scope so the next sprint-end run measures the same thing.
    """
    from services.sprint_manager.merge_baseline import auto_record_enabled, load_baseline

    if not auto_record_enabled():
        log.info("baseline re-record skipped for %s: COMMANDER_BASELINE_AUTO_RECORD is off", repo)
        return False
    if running_fn(repo, project_root):
        log.info("baseline re-record skipped for %s: a sprint is running", repo)
        return False

    def _work() -> None:
        if not _record_lock.acquire(blocking=False):
            return
        try:
            if running_fn(repo, project_root):
                return
            prev = load_baseline(repo, commander_dir)
            _, msg = record_fn(repo=repo, cwd=project_root, commander_dir=commander_dir,
                               pytest_args=prev.pytest_args if prev else None)
            log.info(msg)
        except Exception:  # noqa: BLE001
            log.exception("post-merge baseline recording failed for %s", repo)
        finally:
            _record_lock.release()

    if background:
        threading.Thread(target=_work, name="baseline-record", daemon=True).start()
    else:
        _work()
    return True
