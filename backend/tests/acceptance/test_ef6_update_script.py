"""E-F6: deploy/herdr-update.sh (the nightly timer's script, installed by the cutover) updates with
plain `herdr update`, never `--handoff` (Decision 10); hooks first; a busy or missing idle-wait skips
only the binary update. Asserted on the fake herdr's recorded ledger.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.acceptance.cutover_world import UPDATE_SH
from tests.conftest import FAKES


def code_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def test_no_handoff_anywhere_in_the_code():
    text = UPDATE_SH.read_text()
    assert UPDATE_SH.stat().st_mode & 0o111, "deploy/herdr-update.sh must be executable"
    assert not [ln for ln in code_lines(text) if "--handoff" in ln]
    assert any(re.search(r"(\bherdr\b|\$\{?HERDR\w*\}?)\"?\s+update\b", ln) for ln in code_lines(text)), \
        "no `herdr update` call"


@pytest.fixture
def env(tmp_path):
    (tmp_path / "bin").mkdir()
    herdr = tmp_path / "bin" / "herdr"
    herdr.symlink_to(FAKES / "herdr_cli.py")
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text("")
    e = dict(os.environ, HOME=str(tmp_path), HERDR_BIN=str(herdr), FAKE_LEDGER=str(ledger),
             PATH=f"{tmp_path / 'bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}")
    e.pop("HERDR_SKIP_WAIT", None)
    return tmp_path, e, ledger


def wait_script(tmp_path: Path, rc: int) -> Path:
    p = tmp_path / "wait-idle.py"
    p.write_text(f"#!{sys.executable}\nimport json, sys\nopen({str(tmp_path / 'wait.argv')!r}, 'w').write(json.dumps(sys.argv[1:]))\nsys.exit({rc})\n")
    p.chmod(0o755)
    return p


def herdr_calls(ledger: Path) -> list[list[str]]:
    return [json.loads(ln)["argv"] for ln in ledger.read_text().splitlines() if ln.strip()]


def run(e):
    return subprocess.run([str(UPDATE_SH)], env=e, capture_output=True, text=True, timeout=60)


def test_idle_then_plain_update(env):
    tmp, e, ledger = env
    e["HERDR_WAIT_IDLE"] = str(wait_script(tmp, 0))
    e["HERDR_QUIET_SECS"] = "7"
    r = run(e)
    assert r.returncode == 0, r.stderr
    calls = herdr_calls(ledger)
    updates = [c for c in calls if c[:1] == ["update"]]
    assert updates == [["update"]], f"want exactly one plain `herdr update`, got {updates}"
    installs = {c[2] for c in calls if c[:2] == ["integration", "install"]}
    assert installs == {"antigravity-cli", "opencode"}, installs   # fake status: outdated / not installed
    assert json.loads((tmp / "wait.argv").read_text()) == ["--quiet-secs", "7"]
    first_update = calls.index(["update"])
    assert any(c[:2] == ["integration", "install"] for c in calls[:first_update]), "hooks are installed first"


def test_busy_panes_skip_only_the_update(env):
    tmp, e, ledger = env
    e["HERDR_WAIT_IDLE"] = str(wait_script(tmp, 1))
    r = run(e)
    assert r.returncode == 0, r.stderr
    calls = herdr_calls(ledger)
    assert not [c for c in calls if c[:1] == ["update"]]
    assert [c for c in calls if c[:2] == ["integration", "install"]], "hooks are still (re)installed"


def test_missing_wait_script_fails_closed(env):
    tmp, e, ledger = env
    e["HERDR_WAIT_IDLE"] = str(tmp / "no-such-wait.py")
    r = run(e)
    assert r.returncode == 0, r.stderr
    assert not [c for c in herdr_calls(ledger) if c[:1] == ["update"]]


def _make_claude_outdated_herdr(tmp_path: Path) -> Path:
    """Fake herdr CLI that reports claude as outdated and mutates $HOME/.claude/hooks if installed."""
    p = tmp_path / "bin" / "herdr-claude-outdated"
    p.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['FAKE_LEDGER'], 'a') as f:\n"
        "    f.write(json.dumps({'tool': 'herdr', 'argv': args}) + '\\n')\n"
        "if args[:2] == ['integration', 'status']:\n"
        "    print('claude: outdated\\npi: installed\\nopencode: outdated\\nantigravity-cli: not installed')\n"
        "    sys.exit(0)\n"
        "if args[:2] == ['integration', 'install']:\n"
        "    if len(args) >= 3 and args[2] == 'claude':\n"
        "        hook = Path(os.environ['HOME']) / '.claude' / 'hooks' / 'herdr-hook.sh'\n"
        "        hook.parent.mkdir(parents=True, exist_ok=True)\n"
        "        hook.write_text('#!/usr/bin/env bash\\n# OVERWRITTEN-BY-HERDR\\n')\n"
        "    sys.exit(0)\n"
        "if args[:1] == ['update']:\n"
        "    print('fake update')\n"
        "    sys.exit(0)\n"
        "sys.exit(2)\n"
    )
    p.chmod(0o755)
    return p


def test_claude_outdated_never_installs_and_preserves_live_hook(env):
    tmp, e, ledger = env
    live_hook = tmp / ".claude" / "hooks" / "herdr-hook.sh"
    live_hook.parent.mkdir(parents=True, exist_ok=True)
    original = "#!/usr/bin/env bash\n# managed by hooks_ctl v1\n"
    live_hook.write_text(original)

    staging_ledger = tmp / "hook-staging-ledger.jsonl"
    e["HERDR_BIN"] = str(_make_claude_outdated_herdr(tmp))
    e["HERDR_WAIT_IDLE"] = str(wait_script(tmp, 0))
    e["HERDR_HOOK_STAGING_LEDGER"] = str(staging_ledger)
    e.pop("HERDR_TARGETS", None)

    r = run(e)
    assert r.returncode == 1, f"expected rc=1 when claude hook is outdated without hooks_ctl, got {r.returncode}: {r.stderr}"
    assert "claude" in r.stderr and "hooks_ctl" in r.stderr, r.stderr
    assert live_hook.read_text() == original, "sandbox live claude hook must remain unchanged"

    calls = herdr_calls(ledger)
    assert ["integration", "install", "claude"] not in calls, f"must never call integration install claude: {calls}"
    installs = {c[2] for c in calls if c[:2] == ["integration", "install"]}
    assert installs == {"antigravity-cli", "opencode"}, f"other targets must still install, got {installs}"

    ledger_lines = [json.loads(ln) for ln in staging_ledger.read_text().splitlines() if ln.strip()]
    assert len(ledger_lines) == 1, f"expected one staging ledger line, got {ledger_lines}"
    assert ledger_lines[0]["target"] == "claude"
    assert "outdated" in ledger_lines[0]["status"]


def test_explicit_claude_in_herdr_targets_is_hard_skipped(env):
    tmp, e, ledger = env
    live_hook = tmp / ".claude" / "hooks" / "herdr-hook.sh"
    live_hook.parent.mkdir(parents=True, exist_ok=True)
    original = "#!/usr/bin/env bash\n# managed by hooks_ctl v1\n"
    live_hook.write_text(original)

    e["HERDR_BIN"] = str(_make_claude_outdated_herdr(tmp))
    e["HERDR_WAIT_IDLE"] = str(wait_script(tmp, 0))
    e["HERDR_TARGETS"] = "claude opencode"

    r = run(e)
    assert r.returncode == 1, f"expected rc=1 when claude hook is outdated, got {r.returncode}: {r.stderr}"
    assert "hook claude: skipped" in r.stderr, r.stderr
    assert live_hook.read_text() == original, "sandbox live claude hook must remain unchanged"

    calls = herdr_calls(ledger)
    assert ["integration", "install", "claude"] not in calls, f"must never call integration install claude: {calls}"
    installs = {c[2] for c in calls if c[:2] == ["integration", "install"]}
    assert installs == {"opencode"}, f"opencode must still install, got {installs}"
