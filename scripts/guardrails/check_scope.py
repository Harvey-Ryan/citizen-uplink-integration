"""Guardrails for citizen-uplink-integration pull requests.

Reads .github/scope.json and checks the files and added lines of a pull request
against the project's rules (CLAUDE.md, "Rules for every change"). CI runs it on
every pull request (.github/workflows/guardrails.yml); run it locally before you
open one:

    python scripts/guardrails/check_scope.py --base origin/main
    python scripts/guardrails/check_scope.py --which src/uplink/radio/player.py
    python scripts/guardrails/check_scope.py --codeowners     # prints .github/CODEOWNERS

Exit 0 = every rule passes, 1 = a rule failed (each failure printed), 2 = bad use.

Standard library only: it must run on a bare runner before anything is installed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCOPE_FILE = ROOT / ".github" / "scope.json"

# Added lines are checked only in shipped code (tests and docs may quote anything).
CODE_PREFIXES = ("src/", "scripts/", "assets/", "installer.iss", "SmartCitizen.spec")
URL_RE = re.compile(r"https?://([A-Za-z0-9.-]+)")
SKIP_RE = re.compile(
    r"pytest\.mark\.(skip|skipif|xfail)\b|pytest\.(skip|xfail)\(|unittest\.skip|@skip\b"
)
USER_PATH_RE = re.compile(
    r"[A-Za-z]:[\\/]+Users[\\/]+(?!<)|/home/[a-z]|\bjeckl\b|LocalAI", re.IGNORECASE
)
SECRET_RE = re.compile(
    r"asopd_[A-Za-z0-9_-]{12,}|asopw_[A-Za-z0-9_-]{12,}"
    r"|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|sk-[A-Za-z0-9]{20,}|xox[abp]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|discord(app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+"
)


def load_scope(path: Path = SCOPE_FILE) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _glob_to_re(pattern: str) -> re.Pattern:
    """A gitignore-style glob: '**' crosses folders, '*' and '?' don't; a pattern with
    no '/' matches a name in any folder only when it is '*' (everything)."""
    if pattern == "*":
        return re.compile(r".*")
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + r"(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + r".*", i + 2
        elif pattern[i] == "*":
            out, i = out + r"[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + r"[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def section_of(path: str, scope: dict) -> str:
    """The section a file belongs to: the last rule whose pattern matches."""
    found = None
    for rule in scope["rules"]:
        if _glob_to_re(rule["pattern"]).match(path):
            found = rule["section"]
    if found is None:
        raise ValueError(f"no rule matches {path}")
    return found


@dataclass
class Change:
    status: str  # A, M, D, R
    path: str
    added: list = field(default_factory=list)  # added lines (text only)


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout


def changes_since(base: str, head: str = "HEAD") -> list:
    """Files changed between the merge base of base and head, and head, with added lines."""
    mb = _git("merge-base", base, head).strip()
    out = []
    for line in _git("diff", "--name-status", "-M", mb, head).splitlines():
        parts = line.split("\t")
        status = parts[0][0]
        out.append(Change(status, parts[-1].replace("\\", "/")))
    by_path = {c.path: c for c in out}
    current = None
    for line in _git("diff", "-U0", "-M", mb, head).splitlines():
        if line.startswith("+++ "):
            p = line[4:]
            current = by_path.get(p[2:] if p.startswith("b/") else p)
        elif line.startswith("+") and current is not None:
            current.added.append(line[1:])
    return out


# The checker and its tests hold the very patterns they look for. Both are core
# (maintainer only), so their content is not scanned.
SELF_FILES = ("scripts/guardrails/check_scope.py", "tests/test_guardrails.py")


def check(changes: list, scope: dict, author: str = "", labels: tuple = ()) -> list:
    """Every rule failure as one line of text. Empty = passes."""
    fails = []
    override = scope["override_label"] in labels
    maintainer = author.lower() == scope["maintainer"].lower()
    sections = {}
    for c in changes:
        sections.setdefault(section_of(c.path, scope), []).append(c.path)

    if len(changes) > scope["max_files"] and not override:
        fails.append(
            f"too many files: {len(changes)} (at most {scope['max_files']} per pull request; "
            f"split it, or the maintainer adds '{scope['override_label']}')"
        )
    # (the maintainer may pair core files, such as a CLAUDE.md, with one other section)
    counted = {s: p for s, p in sections.items() if not (maintainer and s == "core")} or sections
    if len(counted) > 1 and not override:
        fails.append(
            "more than one section in one pull request: "
            + ", ".join(f"{s} ({len(p)} files)" for s, p in sorted(counted.items()))
            + f". One section per pull request, or the maintainer adds '{scope['override_label']}'"
        )
    if "core" in sections and not maintainer and not override:
        fails.append(
            "core files changed by someone who is not the maintainer: "
            + ", ".join(sections["core"][:10])
            + ". Core is maintainer only (see CLAUDE.md); open an issue instead"
        )

    allowed = {h.lower() for h in scope["allowed_hosts"]}
    for c in changes:
        if c.status == "D" and c.path.startswith("tests/") and not override:
            fails.append(
                f"{c.path}: a test file is deleted. Tests are never removed to make a change pass"
            )
        if c.path in SELF_FILES:
            continue
        in_code = c.path.startswith(CODE_PREFIXES)
        for text in c.added:
            if c.path.startswith("tests/") and SKIP_RE.search(text):
                fails.append(
                    f"{c.path}: adds a skip or xfail ('{text.strip()[:80]}'). "
                    "Fix the code, never skip the test"
                )
            if SECRET_RE.search(text):
                fails.append(
                    f"{c.path}: looks like a secret or token ('{text.strip()[:40]}...'). "
                    "Never commit one"
                )
            if not in_code:
                continue
            for host in URL_RE.findall(text):
                h = host.lower().rstrip(".")
                if h not in allowed and not any(h.endswith("." + a) for a in allowed):
                    fails.append(
                        f"{c.path}: names a host that isn't allowed: {h}. "
                        "New hosts are a core change (.github/scope.json allowed_hosts)"
                    )
            if USER_PATH_RE.search(text):
                fails.append(
                    f"{c.path}: a hard-coded personal path or PC name ('{text.strip()[:80]}'). "
                    "Use AppSettings or a resolved folder"
                )
    return fails


def codeowners(scope: dict) -> str:
    lines = [
        "# Generated from .github/scope.json by scripts/guardrails/check_scope.py --codeowners.",
        "# Do not edit by hand: change scope.json, then regenerate. The last matching line wins.",
    ]
    for rule in scope["rules"]:
        pat = rule["pattern"]
        pat = (
            "*"
            if pat == "*"
            else ("/" + pat if "/" in pat.rstrip("*") and not pat.startswith("**") else pat)
        )
        if pat.endswith("/**"):
            pat = pat[:-2]
        owners = " ".join("@" + o for o in scope["sections"][rule["section"]]["owners"])
        lines.append(f"{pat} {owners}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--base", help="the branch or commit the pull request goes into (e.g. origin/main)"
    )
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--author", default=os.environ.get("PR_AUTHOR", ""))
    ap.add_argument("--labels", default=os.environ.get("PR_LABELS", ""), help="comma-separated")
    ap.add_argument("--which", nargs="+", help="print the section of each file")
    ap.add_argument(
        "--codeowners", action="store_true", help="print the CODEOWNERS this scope map makes"
    )
    a = ap.parse_args(argv)
    scope = load_scope()
    if a.codeowners:
        sys.stdout.write(codeowners(scope))
        return 0
    if a.which:
        for p in a.which:
            print(f"{section_of(p.replace(os.sep, '/'), scope)}\t{p}")
        return 0
    if not a.base:
        ap.error("--base is needed")
    labels = tuple(x.strip() for x in a.labels.split(",") if x.strip())
    changes = changes_since(a.base, a.head)
    fails = check(changes, scope, a.author, labels)
    have = Path(ROOT / ".github" / "CODEOWNERS")
    if have.exists() and have.read_text(encoding="utf-8").replace("\r\n", "\n") != codeowners(
        scope
    ):
        fails.append(
            ".github/CODEOWNERS is out of step with .github/scope.json: "
            "run scripts/guardrails/check_scope.py --codeowners > .github/CODEOWNERS"
        )
    for c in changes:
        print(f"{c.status}  {section_of(c.path, scope):8} {c.path}")
    if fails:
        print("\nGuardrails FAILED:")
        for f in fails:
            print("  - " + f)
        return 1
    print(f"\nGuardrails passed ({len(changes)} files).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
