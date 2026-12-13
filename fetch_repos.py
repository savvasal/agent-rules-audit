#!/usr/bin/env python3
"""Sample active public GitHub repositories containing AGENTS.md, CLAUDE.md, or .cursorrules.

Writes manifest.json and caches raw instruction files + CI metadata under raw/.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
MANIFEST_PATH = BASE_DIR / "manifest.json"

TARGET_SAMPLE_SIZE = 80
TARGET_FILES = ("AGENTS.md", "CLAUDE.md", ".cursorrules")
SECONDARY_FILES = (".github/copilot-instructions.md",)

EXCLUDED_NAME_SUBSTRINGS = (
    "awesome",
    "cursorrules",
    "prompts",
    "cheatsheet",
    "interview",
    "roadmap",
    "study-plan",
    "free-programming",
    "public-apis",
    "build-your-own-x",
)

LINTER_CONFIG_PATTERNS = (
    ".pre-commit-config.yaml",
    ".husky",
    "ruff.toml",
    ".ruff.toml",
    "biome.json",
    "biome.jsonc",
    ".eslintrc",
    ".eslintrc.js",
    ".eslintrc.cjs",
    ".eslintrc.json",
    ".eslintrc.yml",
    "eslint.config.js",
    "eslint.config.mjs",
    "eslint.config.ts",
    ".golangci.yml",
    ".golangci.yaml",
    "clippy.toml",
    ".clippy.toml",
    "rustfmt.toml",
    ".rubocop.yml",
    "tsconfig.json",
    "mypy.ini",
    ".flake8",
    "pyproject.toml",
    "package.json",
    "Makefile",
)


def http_get(url: str, timeout: int = 15) -> tuple[int, bytes]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "savvas-agent-rules-audit/1.0",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:
        return 0, b""


def search_candidate_repos(pages: int = 6) -> list[dict]:
    candidates: list[dict] = []
    seen: set[str] = set()
    for page in range(1, pages + 1):
        url = (
            "https://api.github.com/search/repositories"
            f"?q=stars:%3E1000+pushed:%3E2026-06-01&sort=stars&order=desc&per_page=100&page={page}"
        )
        status, body = http_get(url, timeout=20)
        if status == 403 or status == 429:
            print(f"Rate limited on search page {page}, sleeping 65s...")
            time.sleep(65)
            status, body = http_get(url, timeout=20)
        if status != 200 or not body:
            print(f"Search page {page} failed with status {status}")
            break
        data = json.loads(body.decode("utf-8"))
        items = data.get("items", [])
        if not items:
            break
        for repo in items:
            full_name = repo["full_name"]
            if full_name in seen:
                continue
            seen.add(full_name)
            if repo.get("fork") or repo.get("archived"):
                continue
            if not repo.get("language"):
                continue
            lower_name = full_name.lower()
            if any(sub in lower_name for sub in EXCLUDED_NAME_SUBSTRINGS):
                continue
            topics = [t.lower() for t in (repo.get("topics") or [])]
            if any("awesome" in t or "list" == t for t in topics):
                continue
            candidates.append(
                {
                    "full_name": full_name,
                    "stars": repo["stargazers_count"],
                    "language": repo["language"],
                    "default_branch": repo["default_branch"],
                    "pushed_at": repo["pushed_at"],
                    "html_url": repo["html_url"],
                    "description": (repo.get("description") or "")[:200],
                }
            )
        time.sleep(1.0)
    return candidates


def probe_repo_files(repo: dict) -> dict | None:
    full_name = repo["full_name"]
    branch = repo["default_branch"]
    found: dict[str, str] = {}
    for fname in TARGET_FILES + SECONDARY_FILES:
        url = f"https://raw.githubusercontent.com/{full_name}/{branch}/{fname}"
        status, body = http_get(url, timeout=12)
        if status == 200 and body:
            text = body.decode("utf-8", errors="replace")
            if text.strip():
                found[fname] = text
    if not any(f in found for f in TARGET_FILES):
        return None
    return {**repo, "found_files": found}


def fetch_ci_and_tree_metadata(repo: dict, tmp_root: Path) -> dict:
    full_name = repo["full_name"]
    slug = full_name.replace("/", "__")
    repo_raw_dir = RAW_DIR / slug
    repo_raw_dir.mkdir(parents=True, exist_ok=True)

    # Save instruction files
    saved_files: list[str] = []
    for fname, content in repo["found_files"].items():
        safe_name = fname.replace("/", "__")
        (repo_raw_dir / safe_name).write_text(content, encoding="utf-8")
        saved_files.append(fname)

    # Shallow blobless clone to inspect tree & CI workflows without GitHub API rate limits
    clone_dir = tmp_root / slug
    ci_workflows: dict[str, str] = {}
    cursor_rules_dir_files: list[str] = []
    tree_files: list[str] = []
    linter_configs: list[str] = []
    has_husky = False
    has_precommit = False

    try:
        subprocess.run(
            [
                "git",
                "clone",
                "--depth=1",
                "--filter=blob:none",
                "--no-checkout",
                f"https://github.com/{full_name}.git",
                str(clone_dir),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        ls_out = subprocess.check_output(
            ["git", "-C", str(clone_dir), "ls-tree", "-r", "--name-only", "HEAD"],
            text=True,
            timeout=15,
        )
        tree_files = [line.strip() for line in ls_out.splitlines() if line.strip()]

        workflow_paths = [
            p
            for p in tree_files
            if p.startswith(".github/workflows/") and (p.endswith(".yml") or p.endswith(".yaml"))
        ]
        for wf in workflow_paths[:10]:
            try:
                wf_text = subprocess.check_output(
                    ["git", "-C", str(clone_dir), "show", f"HEAD:{wf}"],
                    text=True,
                    errors="replace",
                    timeout=15,
                )
                ci_workflows[wf] = wf_text
            except Exception:
                pass

        cursor_rules_dir_files = [
            p for p in tree_files if p.startswith(".cursor/rules/") and (p.endswith(".mdc") or p.endswith(".md"))
        ]

        # Check root or shallow linter configs
        tree_set = set(tree_files)
        for pat in LINTER_CONFIG_PATTERNS:
            if pat == ".husky":
                if any(p.startswith(".husky/") for p in tree_files):
                    has_husky = True
                    linter_configs.append(".husky")
            elif pat in tree_set or any(p.endswith("/" + pat) for p in tree_files):
                if pat == ".pre-commit-config.yaml":
                    has_precommit = True
                linter_configs.append(pat)

        # Also fetch package.json or pyproject.toml or Makefile if present at root for script/linter verification
        for build_file in ("package.json", "pyproject.toml", "Makefile"):
            if build_file in tree_set:
                try:
                    bf_text = subprocess.check_output(
                        ["git", "-C", str(clone_dir), "show", f"HEAD:{build_file}"],
                        text=True,
                        errors="replace",
                        timeout=15,
                    )
                    (repo_raw_dir / f"_meta_{build_file}").write_text(bf_text[:50000], encoding="utf-8")
                except Exception:
                    pass
    except Exception as e:
        print(f"Clone/tree warning for {full_name}: {e}")
    finally:
        if clone_dir.exists():
            shutil.rmtree(clone_dir, ignore_errors=True)

    meta = {
        "full_name": full_name,
        "slug": slug,
        "stars": repo["stars"],
        "language": repo["language"],
        "default_branch": repo["default_branch"],
        "pushed_at": repo["pushed_at"],
        "html_url": repo["html_url"],
        "instruction_files": saved_files,
        "cursor_rules_dir_count": len(cursor_rules_dir_files),
        "workflow_files": list(ci_workflows.keys()),
        "linter_configs": sorted(set(linter_configs)),
        "has_precommit": has_precommit,
        "has_husky": has_husky,
        "total_repo_files": len(tree_files),
    }
    (repo_raw_dir / "_repo_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    if ci_workflows:
        combined_wf = "\n\n".join(f"# === {k} ===\n{v}" for k, v in ci_workflows.items())
        (repo_raw_dir / "_ci_workflows.yml").write_text(combined_wf, encoding="utf-8")

    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch agent instruction files and CI metadata.")
    parser.add_argument(
        "--from-manifest",
        action="store_true",
        help="Re-download raw/ files for repositories listed in manifest.json without re-searching GitHub.",
    )
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if args.from_manifest:
        if not MANIFEST_PATH.exists():
            raise FileNotFoundError(f"Manifest not found: {MANIFEST_PATH}")
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        print(f"Re-fetching {len(manifest)} repositories from {MANIFEST_PATH}...")
        selected: list[dict] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
            futures = {pool.submit(probe_repo_files, repo): repo for repo in manifest}
            for fut in concurrent.futures.as_completed(futures):
                res = fut.result()
                if res is not None:
                    selected.append(res)
    else:
        print("Searching active public GitHub repositories...")
        candidates = search_candidate_repos(pages=6)
        print(f"Found {len(candidates)} candidate code repositories. Probing for instruction files...")

        matched: list[dict] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
            futures = {pool.submit(probe_repo_files, repo): repo for repo in candidates}
            for fut in concurrent.futures.as_completed(futures):
                res = fut.result()
                if res is not None:
                    matched.append(res)

        # Sort deterministically by stars descending and cap at TARGET_SAMPLE_SIZE
        matched.sort(key=lambda r: r["stars"], reverse=True)
        print(f"Matched {len(matched)} repositories with AGENTS.md / CLAUDE.md / .cursorrules.")
        selected = matched[:TARGET_SAMPLE_SIZE]
        print(f"Selected top {len(selected)} repositories. Fetching CI & repo metadata...")

    manifest_entries: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="agent_rules_audit_") as tmp:
        tmp_root = Path(tmp)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futs = [pool.submit(fetch_ci_and_tree_metadata, repo, tmp_root) for repo in selected]
            for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
                meta = fut.result()
                manifest_entries.append(meta)
                if i % 10 == 0 or i == len(selected):
                    print(f"  Processed {i}/{len(selected)} repos")

    manifest_entries.sort(key=lambda r: r["stars"], reverse=True)
    if not args.from_manifest:
        MANIFEST_PATH.write_text(json.dumps(manifest_entries, indent=2), encoding="utf-8")
        print(f"Wrote {len(manifest_entries)} entries to {MANIFEST_PATH}")
    else:
        print(f"Refreshed raw/ for {len(manifest_entries)} repositories.")


if __name__ == "__main__":
    main()
