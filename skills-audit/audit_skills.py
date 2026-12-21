#!/usr/bin/env python3
"""Static audit of SKILL.md files across the 25 repositories in manifest.json."""

import csv
import json
import os
import re
import statistics
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
MANIFEST_PATH = HERE / "manifest.json"
OUT_CSV = HERE / "results_2026-12-21.csv"

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
CMD_RE = re.compile(
    r"(`[^`\n]*\b(?:pytest|npm test|pnpm test|yarn test|vitest|jest|ruff|eslint|mypy|tsc|cargo test|go test|python3?|uv run|bash|sh|node|npx|make|bun)\b[^`\n]*`|"
    r"```(?:bash|sh|zsh|shell|console)?\n.*?\b(?:pytest|npm|pnpm|yarn|vitest|jest|ruff|eslint|mypy|tsc|cargo|go|python3?|uv|bash|sh|node|npx|make|bun)\b.*?```)",
    re.DOTALL | re.IGNORECASE,
)
UNIVERSAL_RE = re.compile(
    r"\b(always|never|must|do not hallucinate|best practices|clean code)\b",
    re.IGNORECASE,
)
SCRIPT_REF_RE = re.compile(r"\b(scripts/|references/|assets/|templates/)", re.IGNORECASE)
SCRIPT_EXTS = {".py", ".sh", ".bash", ".zsh", ".js", ".ts", ".mjs", ".cjs", ".go", ".rs", ".rb", ".ps1"}


def fetch_repo_meta(repo: str) -> dict:
    url = f"https://api.github.com/repos/{repo}"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "agent-skills-audit"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError:
        return {}


def sparse_clone_skills(repo: str, clone_root: Path) -> tuple[Path, list[str]]:
    dest = clone_root / repo.replace("/", "__")
    if not dest.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", "--filter=blob:none", "--no-checkout", f"https://github.com/{repo}.git", str(dest)],
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )
    ls = subprocess.run(
        ["git", "-C", str(dest), "ls-tree", "-r", "--name-only", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    all_paths = ls.stdout.splitlines()
    targets = [p for p in all_paths if os.path.basename(p).lower() == "skill.md"]
    for i in range(0, len(targets), 100):
        subprocess.run(
            ["git", "-C", str(dest), "checkout", "HEAD", "--"] + targets[i : i + 100],
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )
    return dest, all_paths


def main():
    manifest = json.loads(MANIFEST_PATH.read_text())
    rows = []
    with tempfile.TemporaryDirectory(prefix="skills_audit_") as tmp:
        clone_root = Path(tmp)
        for item in manifest:
            repo = item["repo"]
            print(f"Auditing {repo}...")
            meta = fetch_repo_meta(repo)
            dest, all_paths = sparse_clone_skills(repo, clone_root)
            all_lower = [p.lower() for p in all_paths]

            has_evals = any(
                any(tok in p for tok in ["/eval", "evals/", "benchmark", "grader", "promptfoo"])
                for p in all_lower
            )
            workflows = sum(1 for p in all_lower if p.startswith(".github/workflows/") and (p.endswith(".yml") or p.endswith(".yaml")))
            scripts = sum(1 for p in all_lower if os.path.splitext(p)[1] in SCRIPT_EXTS)
            tests = sum(
                1 for p in all_lower
                if ("test" in p or "spec" in p) and (os.path.splitext(p)[1] in SCRIPT_EXTS or p.endswith((".yml", ".yaml")))
            )
            has_agents = any(os.path.basename(p) == "agents.md" for p in all_lower)
            has_claude = any(os.path.basename(p) == "claude.md" for p in all_lower)
            has_copilot = ".github/copilot-instructions.md" in all_lower

            skills = []
            excluded = 0
            for p in all_paths:
                if os.path.basename(p).lower() == "skill.md":
                    low = p.lower()
                    if "/fixtures/" in low or "/test/" in low or "/tests/" in low:
                        excluded += 1
                        continue
                    skills.append(p)

            toks = []
            fm = tools = cmd = univ = prog = 0
            for sp in skills:
                fp = dest / sp
                if not fp.exists() or fp.is_symlink():
                    continue
                txt = fp.read_text(errors="replace")
                toks.append(round(len(txt) / 4))
                m = FM_RE.match(txt)
                if m:
                    fm += 1
                    fm_low = m.group(1).lower()
                    if "allowed-tools:" in fm_low or "\ntools:" in fm_low or fm_low.startswith("tools:"):
                        tools += 1
                if CMD_RE.search(txt):
                    cmd += 1
                if UNIVERSAL_RE.search(txt):
                    univ += 1
                if SCRIPT_REF_RE.search(txt):
                    prog += 1

            n = len(toks)
            stars = meta.get("stargazers_count", item.get("stars", 0))
            forks = meta.get("forks_count", item.get("forks", 0))
            rows.append({
                "repo": repo,
                "quadrant": item["quadrant"],
                "category": item["category"],
                "stars": stars,
                "forks": forks,
                "stars_per_fork": round(stars / forks, 1) if forks else 0.0,
                "language": meta.get("language") or item.get("language") or "",
                "clean_skill_md_count": n,
                "excluded_fixture_skill_md": excluded,
                "median_tokens": round(statistics.median(toks)) if n else 0,
                "max_tokens": max(toks) if n else 0,
                "frontmatter_pct": round(100 * fm / n) if n else 0,
                "allowed_tools_pct": round(100 * tools / n) if n else 0,
                "runnable_cmd_pct": round(100 * cmd / n) if n else 0,
                "universal_imperative_pct": round(100 * univ / n) if n else 0,
                "progressive_disclosure_pct": round(100 * prog / n) if n else 0,
                "has_evals_dir": has_evals,
                "workflow_count": workflows,
                "script_count": scripts,
                "test_file_count": tests,
                "has_agents_md": has_agents,
                "has_claude_md": has_claude,
                "has_copilot_instructions": has_copilot,
            })

    with open(OUT_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {OUT_CSV}")


if __name__ == "__main__":
    main()
