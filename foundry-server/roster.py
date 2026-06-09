#!/usr/bin/env python3
"""roster.py — model roster + perspective-plan resolver (v0.5, design §3 C1).

One shared stdlib module imported by BOTH the server (foundry_capabilities'
perspective_policy sibling key) and the installer (deployed beside the server
file). It holds:

  * DEFAULT_ROSTER       — the baked safe default (mirrors foundry_env's
                           DEFAULT_SAFE_MANIFEST philosophy: a corrupt/missing
                           user roster degrades to this, never a dead call).
  * ROSTER_SCHEMA_VERSION / POLICY_SCHEMA_VERSION
  * read_roster(home)    — deep-merge the user config.json `model_roster` block
                           over DEFAULT_ROSTER; corrupt/missing/schema-mismatch
                           -> DEFAULT_ROSTER. NEVER raises (mirrors read_manifest).
  * resolve_perspectives(complexity, roster, live_probes) -> a *perspective
                           plan*: a list of (stance, model, angle, independent)
                           tuples sized by complexity, with vendor-expansion,
                           deterministic truncation under max_parallel, lead-self
                           flagged independent:false, and tier-qualified
                           diversity facts.

R8: stdlib only. R9: every model string is a display-name (e.g.
"Claude Opus 4.8 (anthropic)"), never an id. R14: this module holds model
NAMES + policy data ONLY — never secrets, tokens, auth, or presence state.
The server NEVER mutates the frozen recommended_routing contract; this is a
strictly additive sibling projection.
"""

import json
from pathlib import Path
from typing import Any

ROSTER_SCHEMA_VERSION = 1
# Schema version of the perspective-plan OUTPUT shape (distinct from the roster
# input schema). Bumped on a breaking plan-shape change so personas can detect
# a mismatch and fall to their baked default plan (design §4).
POLICY_SCHEMA_VERSION = 1

# The cost-tier ceiling master. Every cheaper perspective is spawnable in-session
# at Tier 0 because the master sits at the ceiling (design §0 / §1).
LEAD_DEFAULT = "Claude Opus 4.8 (anthropic)"

# Ordered complexity bands -> fan-out width. trivial=0 (no fan-out), simple=1,
# medium=2, complex=4 (post-truncation). Matches design §4 / §6.
_COMPLEXITY_ORDER = ("trivial", "simple", "medium", "complex")


def DEFAULT_ROSTER() -> dict[str, Any]:
    """Return a fresh baked-default roster (design §4).

    Built fresh each call so callers never share or mutate a module-level dict
    (same discipline as foundry_env.DEFAULT_SAFE_MANIFEST). The `(copilot)`
    catalog form is the in-session subagent model grammar (O1); the lead default
    carries the `(anthropic)` ceiling form.
    """
    return {
        "schema_version": ROSTER_SCHEMA_VERSION,
        "lead_default": LEAD_DEFAULT,
        "vendors": {
            "anthropic": ["Claude Opus 4.8 (copilot)", "Claude Sonnet 4.6 (copilot)"],
            "openai": ["GPT-5.5 (copilot)", "GPT-5 mini (copilot)"],
            "google": ["Gemini 3.5 Flash (copilot)", "Gemini 3 Pro (copilot)"],
        },
        "stances": {
            "proposer": {"angle": "find options"},
            "challenger": {"angle": "find failure modes"},
            "analyst": {"angle": "map trade-offs"},
            "steelman": {"angle": "defend leading option"},
        },
        "fanout_policy": {
            "trivial": {"max_parallel": 0, "plan": []},
            "simple": {
                "max_parallel": 1,
                "plan": [{"stance": "challenger", "vendors": ["openai"]}],
            },
            "medium": {
                "max_parallel": 2,
                "plan": [
                    {"stance": "challenger", "vendors": ["openai"]},
                    {"stance": "analyst", "vendors": ["google"]},
                ],
            },
            "complex": {
                "max_parallel": 4,
                "plan": [
                    {"stance": "proposer", "vendors": ["anthropic"]},
                    {"stance": "challenger", "vendors": ["openai", "google", "anthropic"]},
                    {"stance": "analyst", "vendors": ["google"]},
                    {"stance": "steelman", "vendors": ["anthropic"]},
                ],
            },
        },
        "caps": {"max_rounds": 2},
    }


def deep_merge(base: dict, overlay: dict) -> dict:
    """Recursively merge ``overlay`` onto a copy of ``base`` (overlay wins).

    Nested dicts merge key-by-key; lists/scalars in the overlay REPLACE the base
    value (a user who supplies vendors:["X"] means exactly ["X"], not an append).
    Pure: neither argument is mutated. Mirrors foundry_server.deep_merge so the
    server, installer, and roster all agree on merge semantics.
    """
    out = dict(base)
    for key, val in overlay.items():
        if key in out and isinstance(out[key], dict) and isinstance(val, dict):
            out[key] = deep_merge(out[key], val)
        else:
            out[key] = val
    return out


def _looks_like_secret_key(key: str) -> bool:
    """True if a config key name smells like a credential (R14 guard).

    Defense-in-depth: the roster is supposed to hold model names + policy only.
    If a user's model_roster block somehow contains a key matching
    key|token|secret|auth, we drop it rather than project it into the plan.
    """
    k = key.lower()
    return any(marker in k for marker in ("key", "token", "secret", "auth", "password", "credential"))


def _strip_secretish(obj: Any) -> Any:
    """Recursively drop any dict keys that look like credentials (R14)."""
    if isinstance(obj, dict):
        return {
            k: _strip_secretish(v)
            for k, v in obj.items()
            if not _looks_like_secret_key(k)
        }
    if isinstance(obj, list):
        return [_strip_secretish(v) for v in obj]
    return obj


def read_roster(home: Path) -> dict[str, Any]:
    """Deep-merge the user config.json `model_roster` over DEFAULT_ROSTER.

    Never raises (design §4 / F1). Failure modes all degrade to DEFAULT_ROSTER:
      * config.json missing                       -> DEFAULT_ROSTER
      * config.json unreadable / invalid JSON     -> DEFAULT_ROSTER
      * no `model_roster` block                   -> DEFAULT_ROSTER
      * `model_roster` not a dict                 -> DEFAULT_ROSTER
      * `model_roster.schema_version` mismatch     -> DEFAULT_ROSTER (the block is
        from a future/older shape we cannot safely merge; fall to default)

    A credential-looking key anywhere in the user roster block is stripped
    before the merge (R14 defense-in-depth).
    """
    default = DEFAULT_ROSTER()
    try:
        cfg_path = Path(home) / "config.json"
        if not cfg_path.is_file():
            return default
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            return default
        user_roster = cfg.get("model_roster")
        if not isinstance(user_roster, dict):
            return default
        # If the user pins a schema_version that we don't recognise, do NOT try
        # to merge a shape we cannot reason about — fall to the safe default.
        sv = user_roster.get("schema_version", ROSTER_SCHEMA_VERSION)
        if sv != ROSTER_SCHEMA_VERSION:
            return default
        user_roster = _strip_secretish(user_roster)
        return deep_merge(default, user_roster)
    except Exception:
        # Categorically never raise — a broken roster must not break routing.
        return default


def _models_for_vendor(roster: dict[str, Any], vendor: str) -> list[str]:
    """First model in the vendor's fallback array, or [] if vendor empty/missing.

    The perspective plan dispatches ONE model per (stance, vendor) tuple — the
    head of the vendor's array. The full array remains the persona-frontmatter
    fallback chain (handled at dispatch, not here).
    """
    vendors = roster.get("vendors") or {}
    models = vendors.get(vendor) or []
    if not isinstance(models, list):
        return []
    return [m for m in models if isinstance(m, str) and m.strip()]


def _angle_for_stance(roster: dict[str, Any], stance: str) -> str:
    """The configured angle for a stance, or the stance name as a safe fallback."""
    stances = roster.get("stances") or {}
    entry = stances.get(stance) or {}
    angle = entry.get("angle")
    return angle if isinstance(angle, str) and angle.strip() else stance


def _tier_resolved(live_probes: dict[str, Any] | None) -> str:
    """'verified' when an external AI CLI is live (Tier 2 — server controls the
    subprocess binary), else 'unknown' (Tier 0 — in-session subagent; the
    explicit-model param is a REQUEST, not a guarantee). design §4 / F5.
    """
    probes = live_probes or {}

    def avail(name: str) -> bool:
        return bool((probes.get(name) or {}).get("available"))

    # gemini retires 2026-06-18; agy is its successor — either is an external CLI.
    if avail("codex") or avail("gemini") or avail("agy"):
        return "verified"
    return "unknown"


def resolve_perspectives(
    complexity: str,
    roster: dict[str, Any],
    live_probes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve a *perspective plan* for a complexity band (design §3 C1 / §4).

    Returns a POLICY_SCHEMA_VERSION-tagged dict:

        {
          "complexity": <normalized band>,
          "master": <lead_default>,
          "perspectives": [
            {"stance", "model", "angle", "independent"}, ...   # <= max_parallel
          ],
          "caps": {"max_parallel", "max_rounds"},
          "diversity": {"requested_vendors", "resolved", "angle_verified"},
          "truncated": <bool>,
          "policy_schema": POLICY_SCHEMA_VERSION,
        }

    Semantics:
      * A stance whose policy lists vendors:[v1, v2, ...] EXPANDS into one tuple
        per vendor ("challenger across all 3").
      * The full expanded list is truncated to max_parallel DETERMINISTICALLY —
        stable order is policy order, then vendor order within each stance entry.
        No silent cap: `truncated` is set and the caller logs what was dropped.
      * lead-self (a tuple whose resolved model equals the master) is flagged
        independent:false — never counted as cross-model corroboration (F6).
      * Tier-0 in-session resolution -> diversity.resolved="unknown"; Tier-2 live
        external CLI -> "verified" (F5). angle_verified is always True (the angle
        is deterministic from the static roster).
      * Unknown stance / empty vendor -> that tuple is dropped defensively (F10),
        never a crash.
    """
    band = complexity if complexity in _COMPLEXITY_ORDER else "medium"
    master = roster.get("lead_default") or LEAD_DEFAULT
    fanout = (roster.get("fanout_policy") or {}).get(band) or {}
    max_parallel = fanout.get("max_parallel", 0)
    if not isinstance(max_parallel, int) or max_parallel < 0:
        max_parallel = 0
    plan_spec = fanout.get("plan") or []

    requested_vendors: list[str] = []
    expanded: list[dict[str, Any]] = []
    resolved = _tier_resolved(live_probes)

    for entry in plan_spec:
        if not isinstance(entry, dict):
            continue  # F10 defensive
        stance = entry.get("stance")
        if not isinstance(stance, str) or not stance.strip():
            continue  # F10
        vendors = entry.get("vendors") or []
        if not isinstance(vendors, list):
            continue  # F10
        angle = _angle_for_stance(roster, stance)
        for vendor in vendors:
            if not isinstance(vendor, str) or not vendor.strip():
                continue  # F10
            models = _models_for_vendor(roster, vendor)
            if not models:
                continue  # F10 — empty/unknown vendor: drop, never crash
            model = models[0]
            if vendor not in requested_vendors:
                requested_vendors.append(vendor)
            expanded.append({
                "stance": stance,
                "model": model,
                "angle": angle,
                # lead-self: a perspective on the master model is the master's
                # own view, never an independent corroborating vote (F6).
                "independent": (model != master),
            })

    truncated = len(expanded) > max_parallel
    perspectives = expanded[:max_parallel]

    return {
        "complexity": band,
        "master": master,
        "perspectives": perspectives,
        "caps": {
            "max_parallel": max_parallel,
            "max_rounds": (roster.get("caps") or {}).get("max_rounds", 2),
        },
        "diversity": {
            "requested_vendors": requested_vendors,
            "resolved": resolved,
            "angle_verified": True,
        },
        "truncated": truncated,
        "policy_schema": POLICY_SCHEMA_VERSION,
    }
