# Spec Review — VS Code Foundry Design

**Reviewer:** Claude Code (Opus 4.7) spec-review subagent
**Spec:** `/path/to/internal-rnd/docs/plans/2026-05-11-vs-code-foundry-design.md`
**Date:** 2026-05-11
**Branch:** `vs_code_foundry`

## Status: APPROVED with MODERATE issues

The design is implementable as a single bob spawn (probably 2 nested spawns: WP-1..3 docs/templates, then WP-4..10 server+tests+install). It is internally consistent, complete, and the architecture genuinely is leaner than expected because of the May-2026 facts the research surfaced. **No CRITICAL issues — but 3 MODERATE items must be addressed in the bob spawn briefing or as a small spec patch before WP-1.** Detail below.

---

## Issues

### CRITICAL
None.

### MODERATE

**M1 — `~/.claude/agents/*.agent.md` auto-discovery in VS Code is `[UNVERIFIED]` and load-bearing.**
Spec §4.1 puts all five custom agent files at `~/.claude/agents/` and asserts coexistence with the existing `bob.md`/`alf.md`/`pa.md` Claude-format files. Brief 04 §A explicitly tags this `[UNVERIFIED]` ("claim that `.claude/agents/` is also auto-discovered comes from one secondary source" — Visual Studio Magazine 2026-05-04). Brief 02 §3a lists the path but without primary-source attribution. Open Question 2 (§8) acknowledges the risk but the fallback ("document `chat.agentFilesLocations` setting addition") only kicks in **after** install verification fails — by then five files are already laid down in a location that may be a no-op for VS Code Copilot.

**Why it matters:** if the path is not auto-discovered in current VS Code 1.119, every `@foundry`/`@forge`/`@bob` invocation in the chat will silently fall through to the default agent. The user only finds out by checking the Chat Debug References pane.

**Suggested fix:** before WP-2, the bob spawn briefing must require running `code --list-extensions` and probing the actual VS Code customization-loader behavior in the user's installed VS Code. If `~/.claude/agents/*.agent.md` is NOT auto-discovered, generate a `.vscode/settings.json` snippet under templates/ that adds `"chat.agentFilesLocations": ["~/.claude/agents"]` and document it as a required setup step in `setup-vscode-chat.md`. Also ship a workspace fallback: copy the five `*.agent.md` files into `.github/agents/` of the foundry-template workspace as the canonical, primary-source-verified location.

**M2 — Tool count is inconsistent (12 vs 15) and the §4.2 table merges 4 distinct task tools into one row.**
Spec TL;DR and §4.2 prose say "~12 tools." The §4.2 table lists 12 rows but the last row (`foundry_task_*`) expands to 4 sub-tools (`task_create/list/get/update` per §3 line 108). Real surface = 15. Risk-side math ("foundry+pa = ~30 tools") implicitly uses 12 + 18; with 15 it's 33 — still well under the 128 ceiling, so no functional impact, but the contract map and tool-schema test will count 15 and fail the implicit "12" assertion.

**Suggested fix:** in §4.2, change the prose count to "~15 tools (12 logical entries; `foundry_task_*` expands to 4 CRUD sub-tools)." Update the §3 table Impact column from "~12 tools" to "~15 tools." Update §6 Risks "foundry+pa = ~30 tools" to "~33 tools."

**M3 — `tools.tasks: true` capability shape is unverified against MCP 2025-11-25 spec.**
Spec §4.2 declares `tools.tasks: true` as an MCP capability and the foundry-server-sketch.md uses `"tools": {"listChanged": True, "tasks": True}`. The research briefs cite MCP 2025-11-25 Tasks primitive but show no canonical example of the capability JSON shape. The Tasks primitive may be advertised at top-level (`"tasks": {}`) rather than as a sub-capability of `tools` — the MCP spec changelog (linked but not fetched in briefs) is the only authoritative source.

**Why it matters:** If the shape is wrong, VS Code 1.107+ may reject the `initialize` response or silently disable Tasks support — turning every long-running tool (foundry_design, foundry_execute, etc.) into a 30-minute-blocking call that VS Code times out on.

**Suggested fix:** WP-4's first commit must include a smoke-test that connects to a real VS Code 1.119 installation and verifies the `initialize` round-trip + a sample Tasks-returning tool call. If shape is wrong, the spec must be patched and tests re-run before WP-5 begins. Fall back to `"tasks": {}` at top-level if `tools.tasks` is rejected.

### MINOR

**m1 — `GPT-5.5` referenced in §5/§4.1 fallback chains, but global CLAUDE.md uses GPT-5.4 for cross-CLI work.**
Spec uses `model: ['Claude Opus 4.7', 'GPT-5.5', 'Sonnet 4.6]`. Brief 04 confirms GPT-5.5 GA on 2026-04-24 (Pro+/Business/Enterprise only, 7.5x promo multiplier). This is fine but: (a) Pro-tier users will silently fall through to Sonnet 4.6, not GPT-5.5; (b) `foundry_codex` subprocess delegation hits `codex exec` which still uses GPT-5.4 in this environment per CLAUDE.md. Document the asymmetry in `multi-model.md` — Copilot-side fallback uses GPT-5.5 (newer, 1-shot in chat), subprocess Codex uses GPT-5.4 (configured locally).

**m2 — Brief 03 cites pa-server at `$HOME/.claude/skills/pa/server/pa_server.py` (wrong path).**
Spec correctly cites `~/.claude/pa-server/pa_server.py`. Verified actual location: `$HOME/.claude/pa-server/pa_server.py` (1301 LOC). The brief's incorrect path appears in §1.2 and §6.1 of brief 03 — bob should ignore brief 03's path strings and use the spec's path. Add a one-line note in `references/architecture.md` so the inconsistency does not propagate.

**m3 — `vscode:mcp/install?<json>` deeplink example in §4.6 has unescaped curly braces in HTML attribute.**
The literal example `<a href='vscode:mcp/install?{"name":...}'>` will not URL-encode correctly. Real deeplinks need URL-encoded JSON (per Brief 03 §1.4: "URL-encoded-JSON-config"). WP-9 docs must show the encoded form OR a generator script (`scripts/generate-install-link.py`) — otherwise users clicking the README button see "VS Code cannot parse install URL."

**m4 — WP-3 says "~500 LOC" for 4 templates; this is 100-150 LOC each.**
Reasonable for `.vscode/mcp.json.template` and `.mcp.json.template` (small JSON), but `AGENTS.md.template` and `.github/copilot-instructions.md.template` will likely be 200-300 LOC each if they include the cross-tool conventions, hard rules, and forge/bob/alf/pa workflow guidance. Estimate WP-3 at ~800 LOC realistically. No spec patch needed — just don't let bob feel artificial pressure to truncate.

**m5 — Spec §11 implementation order doesn't sequence the "verify VS Code agent path" smoke test (M1) before WP-2.**
Add WP-1.5: "Probe VS Code 1.119 for `~/.claude/agents/*.agent.md` auto-discovery; if not auto, prepend the workspace `.github/agents/` template path to all WP-2 outputs." Without this, WP-2's 5 agent files may need to be moved after WP-10 manual smoke.

---

## Verification Ledger (S030 #37 pattern)

| Claim | Where in spec | Status | Evidence |
|---|---|---|---|
| `~/.claude/pa-server/pa_server.py` ~1300 LOC stdlib | §4.2, §10 | VERIFIED | `wc -l` returns 1301 lines; header confirms "Raw stdio JSON-RPC 2.0" |
| MCP spec 2025-11-25 with Tasks primitive in VS Code 1.107+ | §3, §4.2 | VERIFIED | Brief 03 §8 timeline and §3 Tasks references; brief 03 cites the spec URL |
| `.vscode/mcp.json` uses `servers` not `mcpServers` | §3, §4.4 | VERIFIED | Brief 03 §1.2 schema, §6.1 explicit comparison |
| Custom agent `model:` fallback chain | §5, §4.1 | VERIFIED | Brief 04 §3 sample, §A YAML example with `model: ['Claude Opus 4.7', 'GPT-5.5', 'Claude Opus 4.6']` |
| Subagent max nesting depth 5, cost-tier constraint | §3, §5, §4.1 | VERIFIED | Brief 04 §B "max depth 5" and "requested model cannot exceed the cost tier of the main model" |
| 128-tool ceiling per chat request | §3, §6 | VERIFIED | Brief 03 §5 table, brief 01 §3 |
| `vscode:mcp/install?<json>` deeplink one-click | §4.6, §3 | VERIFIED | Brief 03 §1.4 |
| `chat.useClaudeMdFile` setting auto-loads `~/.claude/CLAUDE.md` | §3, §6 | VERIFIED | Brief 02 §4d "VS Code reads `CLAUDE.md` natively (with `chat.useClaudeMdFile` setting)" |
| BYOK GA in VS Code 1.117 (Apr 22 2026) Business/Enterprise | §3, §5 | VERIFIED | Brief 04 §1 TL;DR and changelog |
| `*.agent.md` rename from `.chatmode.md` early 2026 | §3, §4.1 | VERIFIED | Brief 02 §1 verbatim quote from VS Code custom-agents docs |
| Opus 4.7 GA Apr 16 2026, Pro+/Business/Enterprise | §5, §6 | VERIFIED | Brief 04 §1 model table |
| GPT-5.5 GA Apr 24 2026, Pro+/Business/Enterprise | §4.1, §5 | VERIFIED | Brief 04 §1 model table + changelog link |
| `~/.claude/skills/` auto-discovered as Copilot Agent Skills location | §3 (TL;DR) | VERIFIED | Brief 02 §3 ("`.claude/agents/` and `.claude/skills/` are first-class directory locations"), brief 01 §3 "VS Code 1.110+ explicitly reads `.claude/settings.json`, `.claude/skills/`, `CLAUDE.md`" |
| `~/.claude/agents/*.agent.md` auto-discovered in VS Code | §4.1 | NEEDS-FOLLOWUP | Brief 04 §A explicitly tags `[UNVERIFIED]`, single secondary source. See M1. |
| `tools.tasks: true` is correct MCP 2025-11-25 capability shape | §4.2 | NEEDS-FOLLOWUP | No primary-source citation in any brief; spec invents the shape. See M3. |
| `copilot --agents-list` command for smoke test | §8 | NEEDS-FOLLOWUP | gh-copilot-cli skill confirms `copilot --agent <name>` exists; `--agents-list` not verified in brief 01 or skill references |
| `runSubagent` is parallel by default in VS Code | (implied §5) | FALSE-POSITIVE | Spec correctly states sequential (line 66 in §3 table); no contradiction. |
| Brief 03's pa-server path `$HOME/.claude/skills/pa/server/` | (brief 03 only) | FALSE-POSITIVE for spec | Spec correctly uses `~/.claude/pa-server/`; brief 03 path is wrong but not load-bearing on the spec. See m2. |

---

## Recommendations for Bob's Spawn Briefing

1. **Patch M1, M2, M3 into the spec before WP-1.** Either inline or as an addendum. M1 needs an actual VS Code probe; M2 is a doc fix; M3 needs an early protocol smoke test.
2. **Insert WP-1.5 between WP-1 and WP-2:** "Run VS Code customization-discovery probe. Determine canonical agent file path. Update WP-2 destinations and `setup-vscode-chat.md` accordingly." Without this, WP-2 may produce dead files.
3. **WP-4's exit criteria must include the MCP `initialize` round-trip smoke test against a real VS Code 1.119** (not just stdlib JSON-RPC unit tests). Specifically verify the `tools.tasks` capability is accepted. If rejected, patch shape to top-level `"tasks": {}` and re-run WP-4 before WP-5.
4. **Bob should checkpoint after every WP** (existing precedent — see hard-rules-checklist.md). Given 11 WPs and ~7-10 KLOC, expect 11 commits + 1 final. Do NOT amend.
5. **Pre-spawn, write down the model-string-format decision.** Brief 04 §A YAML uses display-name strings (`'Claude Opus 4.7'`); brief 04 §3 sample TS uses ID strings (`'claude-opus-4-7'`). Spec §5 mixes both. Pick one for `*.agent.md` (recommend display-name per brief 04 §A) and document both forms in `multi-model.md` for users on different platforms.
6. **Honor existing forge/bob/alf/pa coexistence.** The spec asserts no collision (§4.1) but Claude Code agent loader behavior with `*.agent.md` siblings of `*.md` in `~/.claude/agents/` should be empirically verified at WP-2 (cheap: just `claude --agent bob -p "ping"` after WP-2 lands).
7. **Sandbox-aware path.** Spec §1 (Goal 5) inherits `git-cli-bridge`. Confirm `foundry_codex` and `foundry_gemini` tools route through `bridge-mode-detect.sh` per the existing skill, not direct `codex exec`/`gemini -p`. WP-5 must read `~/.claude/skills/git-cli-bridge/SKILL.md` and use that wrapper.
8. **Skip v2 features cleanly.** Spec §6 Phasing v2 lists VS Code extension, marketplace publish, MCP Apps support. Bob must not partially scaffold these in v1 (YAGNI). If tempted to add a `vscode-extension/` directory stub, defer.
9. **No `Co-Authored-By: Claude` lines** — already in §12 hard rules; restating to make sure bob's commit template honors it.
10. **Use the contract-map gate.** Spec §9 has the informal map; WP-1 must emit the formal `progress/contract-map.yaml` via the `component-contract-mapping` skill before any code lands. This is a HARD-RULE per existing forge precedent.

---

## Bottom-line Risk Assessment

The biggest unknowns are M1 (path discovery) and M3 (capability shape). Both are testable in <30 min of probe work before WP-2/WP-4 respectively. Neither blocks the design philosophy — they may force minor file-location or JSON-shape changes mid-build. Worst-case, M1 forces moving 5 files from `~/.claude/agents/` to `.github/agents/` under each foundry-enabled workspace; M3 forces a 1-line capability JSON change. Both within bob's normal correction loop.

The 6-7 hour autonomous estimate is realistic for this scope (~7-10 KLOC, mostly markdown + Python stdlib, single `pa_server` reference pattern). Approve for spawn after the M1/M2/M3 spec patches.
