# KIT v0.1 spec — cross-CLI deliberation snapshot

**Date**: 2026-05-12  
**Trigger**: User invoked forge with directive "use your judgement after consultations with codex/gemini" + 6-hour delivery deadline.  
**Method**: Three independent reviewers in parallel — Claude challenger (via `challenger` skill), Codex (GPT-5.4 via `codex exec`), Gemini (via host-pattern `gemini -p` w/ env-vars-cleared OAuth). Each reviewer received the identical ratification brief (`/tmp/kit-ratification-brief.md`) + the full spec.

## Reviewers

| Reviewer | Mechanism | Outcome file |
|---|---|---|
| Claude challenger | general-purpose agent + `challenger` skill | inlined into the verdict table below |
| Codex (GPT-5.4) | `codex exec --ephemeral -s read-only` | `/tmp/codex-kit-review.md` (volatile) |
| Gemini 3.1 Pro (req) / 2.5-pro (served) | `GOOGLE_CLOUD_PROJECT= GEMINI_API_KEY= gemini -m gemini-3.1-pro-preview -p` | `/tmp/gemini-kit-review.md` (volatile) |

Gemini self-reported `served_by: gemini-2.5-pro` despite the request for `gemini-3.1-pro-preview`. Likely an OAuth-tier downgrade. Review quality acceptable for this purpose; flagged but not blocking.

## The 5 ratification questions

| Q | Topic | Spec position |
|---|---|---|
| Q1 | VSIX skip judgment | Skip VSIX; queue+reveal + auto-opened morning-brief.md is enough proactive surface for v0.1 |
| Q2 | `.vscode/tasks.json` runOn:folderOpen reliability | Use as primary auto-open mechanism with "user pins tab" fallback |
| Q3 | Single `kit.db` vs split | Single SQLite DB in WAL mode for all four tables |
| Q4 | Personalization pattern detection | Passive observation + confirm with "≥ 3 observations across ≥ 2 sessions" threshold |
| Q5 | Outbox prompt format | Markdown with YAML frontmatter |

## Verdicts and final lock

| Question | Claude | Codex | Gemini | Final lock |
|---|---|---|---|---|
| Q1 VSIX skip | CHANGE (relabel only) | SHIP_AS_IS | CHANGE (build minimal VSIX) | **SKIP VSIX** — 2-of-3 — addressable via persona body + `kit_outbox_show` |
| Q2 folderOpen | NEEDS_INVESTIGATION | CHANGE_NEEDED | NEEDS_INVESTIGATION | **Primary = inline emit on first @kit invocation; tasks.json is best-effort polish; document failure modes on hardened Win** |
| Q3 single DB | SHIP_AS_IS | SHIP_AS_IS | SHIP_AS_IS | **Ship single DB** + busy_timeout=5000 + PRAGMA user_version + threading.Lock around writes |
| Q4 personalization | CHANGE_NEEDED | CHANGE_NEEDED | CHANGE_NEEDED | **Explicit-only in v0.1** (`kit_note_preference`); pattern detection deferred to Phase 1.5 (3-of-3) |
| Q5 outbox format | CHANGE_NEEDED | CHANGE_NEEDED | CHANGE_NEEDED | **JSON envelope with `body_md` string field** (3-of-3, R8 violation otherwise) |

## Sixth issue (Claude-only blocker)

**Persona-zoo enumeration is a security and reliability hole.** Three problems:

1. Cross-repo coupling — KIT reads paths inside foundry's state dir on every startup.
2. No validation of agent files — frontmatter or filenames can carry prompt-injection vectors.
3. Unbounded latency — enumeration blocks `initialize`.

**Mitigation locked in spec** (Persona enumeration safety §): 200ms time cap; filename allowlist `[a-z][a-z0-9_-]{0,30}\.agent\.md`; frontmatter schema (name, description, target); reject extra control chars; batch `last_seen` writes; never execute anything in the agent files.

## Overall consensus

**APPROVE_WITH_CHANGES** — all three reviewers concurred. Adjustments above were applied to `kit-functional-spec.md` on 2026-05-12. Spec is now the authoritative contract for Phase 1 implementation by bob.

## Anti-sycophancy notes

This deliberation followed the spirit of the `cross-cli-deliberation` skill — null-hypothesis ballot (each reviewer asked to default REJECT each claim unless evidence convinces) and burden-of-falsification (each CHANGE_NEEDED required a strongest-counter-argument paragraph + concrete recommendation). The 3-of-3 consensus on Q4 and Q5 is structurally meaningful: three independent models from three different vendors with three different training cuts converged on the same falsification.

The 2-of-3 split on Q1 (Gemini wanting VSIX, Claude+Codex content with the skip) was the only genuine disagreement. Gemini's concern is real but addressable via persona-body discipline + `kit_outbox_show` — both of which now exist in the spec. If the v0.1 ship validates that the morning brief is enough proactive surface in practice, Phase 5 VSIX remains optional. If the user reports "KIT is invisible," that's the trigger to revisit Phase 5.
