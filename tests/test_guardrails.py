"""Locks scripts/guardrails/check_scope.py: the scope map, every rule, and CODEOWNERS in step."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "check_scope", ROOT / "scripts" / "guardrails" / "check_scope.py"
)
cs = importlib.util.module_from_spec(_spec)
sys.modules["check_scope"] = cs
_spec.loader.exec_module(cs)

SCOPE = cs.load_scope()
MAINTAINER = SCOPE["maintainer"]


def ch(path, status="M", added=()):
    return cs.Change(status, path, list(added))


def test_sections():
    assert cs.section_of("src/gui/main_window.py", SCOPE) == "app"
    assert cs.section_of("CLAUDE.md", SCOPE) == "core"
    assert cs.section_of("src/gui/CLAUDE.md", SCOPE) == "core"
    assert cs.section_of(".github/workflows/ci.yml", SCOPE) == "core"
    assert cs.section_of("src/utils/asop_link.py", SCOPE) == "core"
    assert cs.section_of("src/uplink/radio/player.py", SCOPE) == "radio"
    assert cs.section_of("src/uplink/web/radio.js", SCOPE) == "radio"
    assert cs.section_of("src/uplink/cockpit/telemetry.py", SCOPE) == "cockpit"
    assert cs.section_of("src/uplink/web/mfdgame.js", SCOPE) == "cockpit"
    assert cs.section_of("src/uplink/web/app.js", SCOPE) == "app"


def test_one_section_passes():
    assert cs.check([ch("src/gui/a.py"), ch("tests/test_a.py")], SCOPE, "someone") == []


def test_two_sections_fail_unless_override():
    changes = [ch("src/gui/a.py"), ch("src/uplink/radio/player.py")]
    assert any("more than one section" in f for f in cs.check(changes, SCOPE, "someone"))
    assert cs.check(changes, SCOPE, "someone", ("scope-override",)) == []


def test_core_is_maintainer_only():
    changes = [ch("CLAUDE.md")]
    assert any("core files" in f for f in cs.check(changes, SCOPE, "someone-else"))
    assert cs.check(changes, SCOPE, MAINTAINER) == []


def test_maintainer_may_pair_core_with_one_section():
    changes = [ch("src/gui/CLAUDE.md"), ch("src/gui/a.py")]
    assert cs.check(changes, SCOPE, MAINTAINER) == []
    assert cs.check(changes + [ch("src/uplink/radio/x.py")], SCOPE, MAINTAINER) != []


def test_too_many_files():
    changes = [ch(f"src/gui/f{i}.py") for i in range(SCOPE["max_files"] + 1)]
    assert any("too many files" in f for f in cs.check(changes, SCOPE, "someone"))


def test_unknown_host_fails_known_host_passes():
    bad = [ch("src/uplink/radio/feed.py", added=['URL = "https://example.net/clips"'])]
    good = [ch("src/utils/x.py", added=['URL = "https://asop.f919.org/api/desktop/me"'])]
    assert any("example.net" in f for f in cs.check(bad, SCOPE, "someone"))
    assert cs.check(good, SCOPE, "someone") == []


def test_hosts_in_tests_are_not_checked():
    assert (
        cs.check([ch("tests/test_x.py", added=['"https://example.net"'])], SCOPE, "someone") == []
    )


def test_skips_and_deleted_tests_fail():
    skip = [ch("tests/test_x.py", added=["@pytest.mark.skip(reason='flaky')"])]
    assert any("skip" in f for f in cs.check(skip, SCOPE, "someone"))
    gone = [ch("tests/test_x.py", status="D")]
    assert any("deleted" in f for f in cs.check(gone, SCOPE, "someone"))


def test_personal_paths_and_secrets_fail():
    path = [ch("src/uplink/radio/x.py", added=[r'ROOT = "C:\Users\jeckl\Spacetoads"'])]
    assert any("personal path" in f for f in cs.check(path, SCOPE, "someone"))
    secret = [ch("src/utils/x.py", added=['TOKEN = "asopd_abcdefghijklmnop1234"'])]
    assert any("secret" in f for f in cs.check(secret, SCOPE, "someone"))


def test_codeowners_in_step():
    have = (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert have == cs.codeowners(
        SCOPE
    ), "run scripts/guardrails/check_scope.py --codeowners > .github/CODEOWNERS"


def test_checker_and_its_tests_are_core_and_not_scanned():
    assert cs.section_of("tests/test_guardrails.py", SCOPE) == "core"
    fails = cs.check(
        [ch("tests/test_guardrails.py", added=["@pytest.mark.skip"])], SCOPE, author="Harvey-Ryan"
    )
    assert fails == []
