#!/usr/bin/env python3
"""Deterministic static analyzer for sampled AGENTS.md, CLAUDE.md, and .cursorrules files.

Reads manifest.json and raw/*, writes results.csv, and prints summary statistics.
"""

from __future__ import annotations

import csv
import json
import re
import statistics
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
MANIFEST_PATH = BASE_DIR / "manifest.json"
RESULTS_CSV = BASE_DIR / "results.csv"

WISHFUL_PATTERNS = [
    r"\bclean code\b",
    r"\bbest practices\b",
    r"\bidiomatic\b",
    r"\bmaintainable\b",
    r"\breadable\b",
    r"\bwell-structured\b",
    r"\bproduction-grade\b",
    r"\bhigh quality\b",
    r"\bdo not hallucinate\b",
    r"\bnever guess\b",
    r"\bthink carefully\b",
    r"\bdouble[- ]check\b",
    r"\bfollow existing (?:patterns|conventions|style)\b",
    r"\bmatch existing (?:patterns|conventions|style)\b",
    r"\bkeep functions small\b",
    r"\bavoid over-?engineering\b",
    r"\bavoid unnecessary\b",
    r"\bdo not break\b",
    r"\bbe concise\b",
    r"\bwrite clear\b",
    r"\bkeep it simple\b",
]

TEST_CMD_RE = re.compile(
    r"(?:`|\b)(?:pytest|uv run pytest|poetry run pytest|npm (?:run )?test|pnpm (?:run )?test|"
    r"yarn test|bun (?:run )?test|cargo test|go test|vitest|jest|mocha|rspec|bundle exec rspec|"
    r"ctest|make test|task test|just test|\./x test|\./gradlew test|gradlew test|mvn test|"
    r"flutter test|dart test|zig build test|mix test|dotnet test)\b",
    re.IGNORECASE,
)

LINT_CMD_RE = re.compile(
    r"(?:`|\b)(?:ruff|eslint|prettier|biome|cargo clippy|cargo fmt|gofmt|golangci-lint|"
    r"flake8|black|isort|rubocop|shellcheck|oxlint|ktlint|detekt|clang-format|"
    r"dart analyze|flutter analyze|\./x fmt|git diff --check|"
    r"npm run lint|pnpm (?:run )?lint|yarn lint|task lint|just lint|"
    r"npm run format|pnpm (?:run )?format|make lint)\b",
    re.IGNORECASE,
)

TYPECHECK_CMD_RE = re.compile(
    r"(?:`|\b)(?:mypy|pyright|tsc\b|svelte-check|vue-tsc|cargo check|go vet|\./x check|"
    r"npm run typecheck|pnpm (?:run )?typecheck|yarn typecheck|bun run typecheck|"
    r"npm run check|pnpm (?:run )?check|make typecheck)\b",
    re.IGNORECASE,
)

BUILD_CMD_RE = re.compile(
    r"(?:`|\b)(?:npm run build|pnpm (?:run )?build|yarn build|bun run build|cargo build|"
    r"go build|cmake\b|make build|task build|just build|\./x build|"
    r"\./gradlew build|gradlew build|mvn package|mvn compile|flutter build|zig build)\b",
    re.IGNORECASE,
)

VERIFICATION_GATE_RE = re.compile(
    r"\b(?:before committing|before pushing|before finishing|before opening a pr|before submitting|"
    r"must pass|run all tests|run the tests|verify your changes|after making changes.*run)\b",
    re.IGNORECASE,
)

CI_TEST_RE = re.compile(
    r"\b(?:pytest|npm test|npm run test|pnpm test|pnpm run test|yarn test|bun test|bun run test|"
    r"cargo test|go test|vitest|jest|rspec|ctest|task test|just test|gradlew test|mvn test|"
    r"flutter test|dart test|mix test|dotnet test|run-tests|unit[- ]test)\b",
    re.IGNORECASE,
)

CI_LINT_RE = re.compile(
    r"\b(?:ruff|eslint|prettier|biome|clippy|cargo fmt|gofmt|golangci-lint|"
    r"flake8|black|isort|rubocop|shellcheck|oxlint|ktlint|detekt|dart analyze|lint)\b",
    re.IGNORECASE,
)

CI_TYPECHECK_RE = re.compile(
    r"\b(?:mypy|pyright|tsc\b|svelte-check|vue-tsc|typecheck|type-check|cargo check|go vet)\b",
    re.IGNORECASE,
)

CI_BUILD_RE = re.compile(
    r"\b(?:npm run build|pnpm (?:run )?build|yarn build|bun run build|cargo build|"
    r"go build|cmake\b|make build|task build|just build|gradlew build|mvn package|mvn compile|"
    r"flutter build|zig build)\b",
    re.IGNORECASE,
)

PATH_OR_CODE_RE = re.compile(
    r"(?:`[^`]+`|[a-zA-Z0-9_.-]+/[a-zA-Z0-9_./-]+|\b[a-zA-Z0-9_.-]+\.(?:py|ts|tsx|js|jsx|rs|go|yml|yaml|json|toml|md|sh|c|cpp|h)\b)"
)


def read_if_exists(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8", errors="replace")
    return ""


def count_wishful_signals(text: str) -> int:
    total = 0
    for pat in WISHFUL_PATTERNS:
        total += len(re.findall(pat, text, flags=re.IGNORECASE))
    return total


def classify_claude_pointer(claude_text: str, agents_chars: int) -> str:
    """Classify a short CLAUDE.md pointer to AGENTS.md by Claude Code import behavior."""
    if not (0 < len(claude_text) < 200 and agents_chars > 0):
        return "none"
    lowered = claude_text.lower()
    if "agents.md" not in lowered and "@agents" not in lowered:
        return "none"
    # Claude Code skips @import parsing inside fenced code blocks and inline backticks.
    no_fences = re.sub(r"```.*?```", " ", claude_text, flags=re.DOTALL)
    no_code = re.sub(r"`[^`]*`", " ", no_fences)
    if re.search(r"(?:^|[\s(])@agents(?:\.md)?\b", no_code, re.IGNORECASE):
        return "at_import"
    if re.search(r"@agents(?:\.md)?\b", claude_text, re.IGNORECASE):
        return "backticked_at"
    return "prose_pointer"


def extract_commands(text: str) -> set[str]:
    """Extract normalized verification commands from a single instruction file."""
    if not text:
        return set()
    cmds: set[str] = set()
    for regex in (TEST_CMD_RE, LINT_CMD_RE, TYPECHECK_CMD_RE, BUILD_CMD_RE):
        for match in regex.findall(text):
            norm = " ".join(match.lstrip("`").lower().split())
            if norm:
                cmds.add(norm)
    return cmds


def split_blocks(text: str) -> list[tuple[str, bool]]:
    """Split markdown into logical blocks: (block_text, is_code_fence)."""
    blocks: list[tuple[str, bool]] = []
    lines = text.splitlines()
    i = 0
    buf: list[str] = []

    def flush_buf() -> None:
        if buf:
            joined = "\n".join(buf).strip()
            if joined:
                blocks.append((joined, False))
            buf.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            flush_buf()
            fence_lines = [line]
            i += 1
            while i < len(lines):
                fence_lines.append(lines[i])
                if lines[i].strip().startswith("```"):
                    i += 1
                    break
                i += 1
            blocks.append(("\n".join(fence_lines), True))
            continue

        if not stripped:
            flush_buf()
            i += 1
            continue

        if stripped.startswith("#") or re.match(r"^(?:[-*+]|\d+\.)\s+", stripped):
            flush_buf()
            buf.append(line)
            i += 1
            while (
                i < len(lines)
                and lines[i].strip()
                and not lines[i].strip().startswith(("#", "```"))
                and not re.match(r"^(?:[-*+]|\d+\.)\s+", lines[i].strip())
                and lines[i].startswith((" ", "\t"))
            ):
                buf.append(lines[i])
                i += 1
            flush_buf()
            continue

        buf.append(line)
        i += 1

    flush_buf()
    return blocks


def classify_blocks(
    text: str,
    ci_runs_tests: bool,
    ci_runs_lint: bool,
    ci_runs_typecheck: bool,
    ci_runs_build: bool,
    has_linter_config: bool,
) -> tuple[int, int, int, float]:
    """Return (backed_tokens, actionable_unverified_tokens, prose_tokens, backed_pct)."""
    backed_chars = 0
    actionable_chars = 0
    prose_chars = 0

    for block_text, is_code in split_blocks(text):
        blen = len(block_text)
        has_test = bool(TEST_CMD_RE.search(block_text))
        has_lint = bool(LINT_CMD_RE.search(block_text))
        has_type = bool(TYPECHECK_CMD_RE.search(block_text))
        has_build = bool(BUILD_CMD_RE.search(block_text))

        is_backed = (
            (has_test and ci_runs_tests)
            or (has_lint and (ci_runs_lint or has_linter_config))
            or (has_type and ci_runs_typecheck)
            or (has_build and ci_runs_build)
        )

        if is_backed:
            backed_chars += blen
        elif is_code or has_test or has_lint or has_type or has_build or PATH_OR_CODE_RE.search(block_text):
            actionable_chars += blen
        else:
            prose_chars += blen

    total_chars = backed_chars + actionable_chars + prose_chars
    backed_pct = round((backed_chars / total_chars * 100), 1) if total_chars else 0.0
    return round(backed_chars / 4), round(actionable_chars / 4), round(prose_chars / 4), backed_pct


def analyze_repo(meta: dict) -> dict:
    slug = meta["slug"]
    repo_dir = RAW_DIR / slug

    agents_text = read_if_exists(repo_dir / "AGENTS.md")
    claude_text = read_if_exists(repo_dir / "CLAUDE.md")
    cursor_text = read_if_exists(repo_dir / ".cursorrules")
    copilot_text = read_if_exists(repo_dir / ".github__copilot-instructions.md")

    ci_text = read_if_exists(repo_dir / "_ci_workflows.yml")
    pkg_json = read_if_exists(repo_dir / "_meta_package.json")
    pyproject = read_if_exists(repo_dir / "_meta_pyproject.toml")
    makefile = read_if_exists(repo_dir / "_meta_Makefile")

    agents_chars = len(agents_text)
    claude_chars = len(claude_text)
    cursor_chars = len(cursor_text)
    copilot_chars = len(copilot_text)

    claude_pointer_type = classify_claude_pointer(claude_text, agents_chars)
    claude_is_pointer = claude_pointer_type != "none"

    agents_cmds = extract_commands(agents_text)
    claude_cmds = set() if claude_is_pointer else extract_commands(claude_text)
    copilot_cmds = extract_commands(copilot_text)
    non_empty_cmd_sets = [s for s in (agents_cmds, claude_cmds, copilot_cmds) if s]
    parallel_cmd_drift = (
        len({frozenset(s) for s in non_empty_cmd_sets}) > 1
        if len(non_empty_cmd_sets) >= 2
        else False
    )

    combined_parts = [t for t in (agents_text, claude_text, cursor_text) if t]
    combined_text = "\n\n".join(combined_parts)
    total_chars = agents_chars + claude_chars + cursor_chars
    total_lines = len(combined_text.splitlines()) if combined_text else 0
    total_words = len(combined_text.split()) if combined_text else 0
    est_tokens_total = round(total_chars / 4)

    # Deduplicated primary tokens (avoid double counting if CLAUDE.md is just a pointer)
    dedup_chars = agents_chars + (0 if claude_is_pointer else claude_chars) + cursor_chars
    est_tokens_dedup = round(dedup_chars / 4)
    dedup_parts = [p for p in (agents_text, "" if claude_is_pointer else claude_text, cursor_text) if p]
    dedup_text = "\n\n".join(dedup_parts)

    is_stub = dedup_chars < 100

    wishful_hits = count_wishful_signals(combined_text)
    has_test_cmd = bool(TEST_CMD_RE.search(combined_text))
    has_lint_cmd = bool(LINT_CMD_RE.search(combined_text))
    has_typecheck_cmd = bool(TYPECHECK_CMD_RE.search(combined_text))
    has_build_cmd = bool(BUILD_CMD_RE.search(combined_text))
    has_any_verif_cmd = has_test_cmd or has_lint_cmd or has_typecheck_cmd or has_build_cmd
    has_verif_gate = bool(VERIFICATION_GATE_RE.search(combined_text))

    # CI / Linter reality check
    has_ci_workflows = len(meta.get("workflow_files", [])) > 0
    has_precommit_or_husky = bool(meta.get("has_precommit") or meta.get("has_husky"))
    linter_configs = meta.get("linter_configs", [])
    has_linter_config = any(
        c not in ("package.json", "pyproject.toml", "Makefile") for c in linter_configs
    )

    ci_and_build_corpus = "\n".join([ci_text, pkg_json, pyproject, makefile])
    ci_runs_tests = bool(CI_TEST_RE.search(ci_text))
    ci_runs_lint = bool(CI_LINT_RE.search(ci_text)) or has_precommit_or_husky
    ci_runs_typecheck = bool(CI_TYPECHECK_RE.search(ci_text))
    ci_runs_build = bool(CI_BUILD_RE.search(ci_text))

    backed_tokens, actionable_unverified_tokens, prose_tokens, backed_token_pct = classify_blocks(
        dedup_text,
        ci_runs_tests=ci_runs_tests,
        ci_runs_lint=ci_runs_lint,
        ci_runs_typecheck=ci_runs_typecheck,
        ci_runs_build=ci_runs_build,
        has_linter_config=has_linter_config,
    )

    wishful_only_no_cmd = (wishful_hits > 0) and (not has_any_verif_cmd) and (not is_stub)
    ci_backed_cmd = (
        (has_test_cmd and ci_runs_tests)
        or (has_lint_cmd and (ci_runs_lint or has_linter_config))
        or (has_typecheck_cmd and ci_runs_typecheck)
    )
    prompt_only_verif = has_any_verif_cmd and (not ci_backed_cmd)

    return {
        "full_name": meta["full_name"],
        "stars": meta["stars"],
        "language": meta["language"] or "",
        "has_agents_md": int(agents_chars > 0),
        "has_claude_md": int(claude_chars > 0),
        "has_copilot_md": int(copilot_chars > 0),
        "claude_is_pointer": int(claude_is_pointer),
        "claude_pointer_type": claude_pointer_type,
        "parallel_cmd_drift": int(parallel_cmd_drift),
        "is_stub": int(is_stub),
        "agents_md_chars": agents_chars,
        "claude_md_chars": claude_chars,
        "total_chars": total_chars,
        "dedup_chars": dedup_chars,
        "total_lines": total_lines,
        "total_words": total_words,
        "est_tokens_total": est_tokens_total,
        "est_tokens_dedup": est_tokens_dedup,
        "wishful_style_hits": wishful_hits,
        "has_test_cmd": int(has_test_cmd),
        "has_lint_cmd": int(has_lint_cmd),
        "has_typecheck_cmd": int(has_typecheck_cmd),
        "has_build_cmd": int(has_build_cmd),
        "has_any_verif_cmd": int(has_any_verif_cmd),
        "has_verif_gate": int(has_verif_gate),
        "wishful_only_no_cmd": int(wishful_only_no_cmd),
        "has_ci_workflows": int(has_ci_workflows),
        "has_precommit_or_husky": int(has_precommit_or_husky),
        "has_linter_config": int(has_linter_config),
        "ci_runs_tests": int(ci_runs_tests),
        "ci_runs_lint": int(ci_runs_lint),
        "ci_runs_typecheck": int(ci_runs_typecheck),
        "ci_backed_cmd": int(ci_backed_cmd),
        "prompt_only_verif": int(prompt_only_verif),
        "backed_tokens": backed_tokens,
        "actionable_unverified_tokens": actionable_unverified_tokens,
        "prose_tokens": prose_tokens,
        "backed_token_pct": backed_token_pct,
        "cursor_rules_dir_count": meta.get("cursor_rules_dir_count", 0),
    }


def pct(num: int, den: int) -> str:
    return f"{(num / den * 100):.1f}%" if den else "0.0%"


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    rows = [analyze_repo(meta) for meta in manifest]

    fieldnames = list(rows[0].keys())
    with RESULTS_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    n = len(rows)
    tokens = sorted(r["est_tokens_dedup"] for r in rows)
    lines = sorted(r["total_lines"] for r in rows)
    median_tokens = tokens[n // 2]
    p90_tokens = tokens[int(n * 0.9)]
    max_tokens = tokens[-1]
    mean_tokens = round(sum(tokens) / n)
    median_lines = lines[n // 2]

    print(f"Audited n = {n} repositories -> {RESULTS_CSV}")
    print(f"Context overhead (dedup est. tokens): median={median_tokens}, mean={mean_tokens}, p90={p90_tokens}, max={max_tokens}")
    print(f"Lines: median={median_lines}, max={lines[-1]}")
    print(f"Over 2,000 tokens (~8KB): {sum(r['est_tokens_dedup'] >= 2000 for r in rows)}/{n} ({pct(sum(r['est_tokens_dedup'] >= 2000 for r in rows), n)})")
    print(f"Over 5,000 tokens (~20KB): {sum(r['est_tokens_dedup'] >= 5000 for r in rows)}/{n} ({pct(sum(r['est_tokens_dedup'] >= 5000 for r in rows), n)})")
    print(f"CLAUDE.md pointer to AGENTS.md: {sum(r['claude_is_pointer'] for r in rows)}/{sum(r['has_claude_md'] for r in rows)}")
    for ptype in ("at_import", "backticked_at", "prose_pointer"):
        pcount = sum(r["claude_pointer_type"] == ptype for r in rows)
        print(f"  - {ptype}: {pcount}")
    print(f"Parallel instruction command drift: {sum(r['parallel_cmd_drift'] for r in rows)}/{n}")
    print(f"Stub (<100 chars): {sum(r['is_stub'] for r in rows)}/{n}")
    print(f"Wishful style signals >= 1: {sum(r['wishful_style_hits'] > 0 for r in rows)}/{n} ({pct(sum(r['wishful_style_hits'] > 0 for r in rows), n)})")
    print(f"Has any concrete verif cmd (test/lint/type/build): {sum(r['has_any_verif_cmd'] for r in rows)}/{n} ({pct(sum(r['has_any_verif_cmd'] for r in rows), n)})")
    print(f"  - Test cmd: {sum(r['has_test_cmd'] for r in rows)}/{n} ({pct(sum(r['has_test_cmd'] for r in rows), n)})")
    print(f"  - Lint cmd: {sum(r['has_lint_cmd'] for r in rows)}/{n} ({pct(sum(r['has_lint_cmd'] for r in rows), n)})")
    print(f"  - Typecheck cmd: {sum(r['has_typecheck_cmd'] for r in rows)}/{n} ({pct(sum(r['has_typecheck_cmd'] for r in rows), n)})")
    print(f"  - Build cmd: {sum(r['has_build_cmd'] for r in rows)}/{n} ({pct(sum(r['has_build_cmd'] for r in rows), n)})")
    print(f"Has verification gate phrasing: {sum(r['has_verif_gate'] for r in rows)}/{n} ({pct(sum(r['has_verif_gate'] for r in rows), n)})")
    print(f"Wishful style ONLY (no concrete cmd): {sum(r['wishful_only_no_cmd'] for r in rows)}/{n} ({pct(sum(r['wishful_only_no_cmd'] for r in rows), n)})")
    print(f"Has CI workflows (.github/workflows): {sum(r['has_ci_workflows'] for r in rows)}/{n} ({pct(sum(r['has_ci_workflows'] for r in rows), n)})")
    print(f"Has pre-commit or husky: {sum(r['has_precommit_or_husky'] for r in rows)}/{n} ({pct(sum(r['has_precommit_or_husky'] for r in rows), n)})")
    print(f"CI-backed verification cmd: {sum(r['ci_backed_cmd'] for r in rows)}/{n} ({pct(sum(r['ci_backed_cmd'] for r in rows), n)})")
    print(f"Prompt-only verification cmd (not matched in CI/linter config): {sum(r['prompt_only_verif'] for r in rows)}/{n} ({pct(sum(r['prompt_only_verif'] for r in rows), n)})")
    median_backed_pct = statistics.median(r["backed_token_pct"] for r in rows)
    total_dedup_tok = sum(r["est_tokens_dedup"] for r in rows)
    total_backed_tok = sum(r["backed_tokens"] for r in rows)
    zero_backed = sum(1 for r in rows if r["backed_tokens"] == 0)
    print(
        f"Externally backed token share: median={median_backed_pct:.1f}%, "
        f"aggregate={pct(total_backed_tok, total_dedup_tok)} ({total_backed_tok}/{total_dedup_tok} tok), "
        f"zero-backed={zero_backed}/{n} ({pct(zero_backed, n)})"
    )
    for label, hook_val in (("With local hooks", 1), ("Without local hooks", 0)):
        sub = [r for r in rows if r["has_precommit_or_husky"] == hook_val]
        sub_toks = [r["est_tokens_dedup"] for r in sub]
        sub_lines = [r["total_lines"] for r in sub]
        sub_wish = sum(r["wishful_style_hits"] > 0 for r in sub)
        print(
            f"{label} (n={len(sub)}): median_tokens={statistics.median(sub_toks):.0f}, "
            f"median_lines={statistics.median(sub_lines):.0f}, max_tokens={max(sub_toks)}, "
            f"wishful_style={sub_wish}/{len(sub)} ({pct(sub_wish, len(sub))})"
        )


if __name__ == "__main__":
    main()
