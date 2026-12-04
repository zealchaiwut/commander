"""Behavioral tests for scripts/check_no_source_text_asserts_in_tests.py (issue #2406)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_no_source_text_asserts_in_tests.py"
_spec = importlib.util.spec_from_file_location("check_src_text", _SCRIPT)
lint = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lint)

_BAD = (
    "from pathlib import Path\n"
    "def test_x():\n"
    "    src = Path('a.py').read_text()\n"
    "    assert 'needle' in src\n"
)


def _tests_dir(tmp_path: Path, files: dict[str, str], allow: list[str] | None = None) -> Path:
    for name, body in files.items():
        (tmp_path / name).write_text(body)
    if allow is not None:
        (tmp_path / ".source-text-allowlist").write_text("\n".join(allow) + "\n")
    return tmp_path


def test_flags_literal_in_source_assert(tmp_path):
    root = _tests_dir(tmp_path, {"test_new.py": _BAD})
    assert lint.main([str(root)]) == 1


def test_flags_regex_search_on_html(tmp_path):
    body = (
        "import re\n"
        "def test_x():\n"
        "    html = open('p.html').read()\n"
        "    assert re.search(r'foo', html)\n"
    )
    assert lint.main([str(_tests_dir(tmp_path, {"test_new.py": body}))]) == 1


def test_allowlisted_file_passes(tmp_path):
    root = _tests_dir(tmp_path, {"test_old.py": _BAD}, allow=["test_old.py"])
    assert lint.main([str(root)]) == 0


def test_behavioral_test_passes(tmp_path):
    body = "def test_x():\n    result = compute()\n    assert 'a' in result\n"
    assert lint.main([str(_tests_dir(tmp_path, {"test_ok.py": body}))]) == 0


def test_sanctioned_2181_exception_passes(tmp_path):
    root = _tests_dir(tmp_path, {"test_2158__fbox_mobile_rule_deduplicated.py": _BAD})
    assert lint.main([str(root)]) == 0


def test_repo_has_no_new_violations():
    """The real tests/ tree must be clean against the checked-in baseline."""
    assert lint.main([]) == 0
