# Public `AGENTS.md` / `CLAUDE.md` Ecosystem Audit (`2026`)

Empirical audit of **80** active, high-star public GitHub code repositories (`95,433–495,975` stars, pushed after `2026-06-01`) containing `AGENTS.md`, `CLAUDE.md`, or `.cursorrules` (audited `2026-12-11`).

**Full write-up:** [Auditing 80 AGENTS.md and CLAUDE.md Files](https://savvas.alexandrou.eu/2026/12/13/auditing-80-agent-instruction-files/?utm_source=github&utm_medium=readme&utm_campaign=agent-rules-audit)

> **Follow-up (`2026-12-21`):** See [`skills-audit/`](skills-audit/README.md) for the companion audit of **25** trending agent skills repositories (`1,578` `SKILL.md` files) seeded from `r/SkillsForAgents`.

## Scope & Selection Criteria
- **Source:** GitHub Repository Search API (`stars:>1000 pushed:>2026-06-01`, sorted by stars descending across 6 pages = `523` active code repositories).
- **Exclusions:**
  - Forks, archived repositories, and repositories without a primary code language (`language: None`).
  - Curated list/prompt/cheatsheet collections (`awesome*`, `*cursorrules*`, `*prompts*`, `*roadmap*`, `public-apis`, `build-your-own-x`).
- **Prevalence in Candidate Pool:** `278 / 523` (`53.2%`) active high-star code repositories contained at least one of `AGENTS.md`, `CLAUDE.md`, or `.cursorrules`.
- **Sample:** Top `80` matching repositories by star count (`25` TypeScript, `15` Python, `13` JavaScript, `8` Rust, `6` Go, `4` Shell, `4` C++, `2` C, `1` Jupyter Notebook, `1` Vim Script).

## Files
- [manifest.json](manifest.json) — Selected repository metadata, stars, languages, detected instruction files, CI workflow paths, and linter configs.
- [fetch_repos.py](fetch_repos.py) — Samples active GitHub repositories, downloads raw instruction files into `raw/`, and inspects `.github/workflows/` and root linter/build configs via shallow blobless git clone.
- [audit_rules.py](audit_rules.py) — Deterministic static analyzer over `raw/*`; writes [results.csv](results.csv).
- [results.csv](results.csv) — Per-repository audit metrics (`80` rows).

## Key Findings (`n = 80`)

### 1. File Adoption & Deduplication
| Signal | Count | Share |
| :--- | :--- | :--- |
| **`AGENTS.md` present** | `75 / 80` | `93.8%` |
| **`CLAUDE.md` present** | `39 / 80` | `48.8%` |
| **`.cursorrules` present** | `0 / 80` | `0.0%` |
| **`.github/copilot-instructions.md` present** | `15 / 80` | `18.8%` |
| **`CLAUDE.md` is a short pointer (`<200` chars) to `AGENTS.md`** | `17 / 39` | `43.6%` of `CLAUDE.md` files |

### 2. Turn-1 Context Overhead (Deduplicated Estimated Tokens, `chars / 4`)
| Metric | Value |
| :--- | :--- |
| **Median** | `2,469` tokens (`144` lines) |
| **Mean** | `3,134` tokens |
| **P90** | `6,420` tokens |
| **Max** | `20,805` tokens (`906` lines — `pbakaus/impeccable`) |
| **Repos injecting `>= 2,000` tokens (`~8 KB`) before turn 1** | `46 / 80` (`57.5%`) |
| **Repos injecting `>= 5,000` tokens (`~20 KB`) before turn 1** | `10 / 80` (`12.5%`) |

### 3. Wishful Style vs. Concrete Verification & CI Backing
| Signal | Count | Share |
| :--- | :--- | :--- |
| **Any concrete verification command (test, lint, typecheck, or build)** | `61 / 80` | `76.2%` |
| — Test command (`pytest`, `npm test`, `cargo test`, `go test`, `task test`, etc.) | `51 / 80` | `63.7%` |
| — Lint / format command (`ruff`, `eslint`, `clippy`, `biome`, `./x fmt`, etc.) | `32 / 80` | `40.0%` |
| — Typecheck command (`tsc`, `mypy`, `pyright`, `cargo check`, `go vet`, `./x check`) | `22 / 80` | `27.5%` |
| — Build command (`npm run build`, `cargo build`, `task build`, etc.) | `26 / 80` | `32.5%` |
| **Explicit verification-gate phrasing ("before committing", "must pass", etc.)** | `41 / 80` | `51.2%` |
| **Wishful style signals (`>= 1` subjective rule, e.g. "clean code", "best practices")** | `27 / 80` | `33.8%` |
| **Wishful style ONLY (no concrete verification commands)** | `2 / 80` | `2.5%` |
| **No concrete verification commands in agent instructions** | `19 / 80` | `23.8%` *(includes `1` stub: `torvalds/linux`)* |
| **GitHub Actions CI present (`.github/workflows/*.yml`)** | `76 / 80` | `95.0%` |
| **Local hooks present (`.pre-commit-config.yaml` or `.husky/`)** | `23 / 80` | `28.7%` |
| **CI-backed verification (prompt command matches CI or linter config)** | `51 / 80` | `63.7%` |
| **Prompt-only verification (command not matched in CI or root linter config)** | `10 / 80` | `12.5%` |

## Re-running
```bash
# Re-download raw/ for the exact 80 repositories in manifest.json and run static audit
python3 fetch_repos.py --from-manifest
python3 audit_rules.py

# Or re-sample top repositories from GitHub Search API
python3 fetch_repos.py
python3 audit_rules.py
```
