# Trending Agent Skills Repositories Audit (`2026-12-21`)

Empirical static audit of **25** popular agent skills repositories (`755` to `~354k` GitHub stars) seeded from the [r/SkillsForAgents traction chart](https://www.reddit.com/r/SkillsForAgents/comments/1ykyarl/which_agent_skills_are_gaining_traction_25_repos/) (`1,578` clean `SKILL.md` files after excluding `3` files in `test/` or `fixtures/` directories).

**Full write-up:** [Auditing 25 Trending Agent Skills Repositories](https://savvas.alexandrou.eu/2026/12/21/auditing-25-trending-agent-skills-repos/?utm_source=github&utm_medium=readme&utm_campaign=agent-rules-audit)

## Files
- [manifest.json](manifest.json) — The 25 repositories with `r/SkillsForAgents` quadrant/category labels, stars, forks, and language metadata.
- [audit_skills.py](audit_skills.py) — Reproducible sparse-clone static analyzer over `SKILL.md` files, CI workflows, scripts, tests, and eval directories.
- [results_2026-12-21.csv](results_2026-12-21.csv) — Per-repository audit metrics (`25` rows).

## Key Findings (`n = 25` Repos, `1,578` `SKILL.md` Files)

| Signal | Count / Value | Share / Note |
| :--- | :--- | :--- |
| **Clean `SKILL.md` files audited** | `1,578` across `25` repos | Excludes `3` files in `test/` or `fixtures/` |
| **Median size per `SKILL.md` (all files)** | `~1,540` tokens | `~1,768` tokens median of repository medians |
| **Skills injecting `>= 2,000` tokens** | `641 / 1,578` | `41%` (`121 / 1,578` or `8%` inject `>= 5,000` tokens) |
| **YAML frontmatter (`name` + `description`)** | `94%` to `100%` per repo | Standard header adopted across the sample |
| **Repos declaring `allowed-tools` or `tools`** | `3 / 25` | `12%` (`88%` leave tool access unbounded) |
| **Repos with eval or benchmark directories** | `10 / 25` | `40%` (`60%` ship no eval harness in the tree) |
| **Repos with GitHub Actions CI** | `16 / 25` | `64%` (`9 / 25` or `36%` have no CI workflows) |
| **Repos with test files** | `18 / 25` | `72%` (`7 / 25` or `28%` have zero test files) |
| **Pure markdown repos (0 scripts, CI, tests)** | `3 / 25` | `12%` |
| **Repos shipping `AGENTS.md` themselves** | `12 / 25` | `48%` (`7 / 25` or `28%` ship `CLAUDE.md`) |

## Re-running
```bash
python3 audit_skills.py
```
