# CONTRIBUTING — vs-code-personal-os

## Dev loop

1. **Clone** (when private remote exists):
   ```bash
   gh repo clone joogy06/vs-code-personal-os
   cd vs-code-personal-os
   ```

2. **Read** in order: [HANDOVER.md](../HANDOVER.md) → [PROJECT.md](../PROJECT.md) → [docs/design.md](design.md) → [AGENTS.md](../AGENTS.md) → [tasks.md](../tasks.md).

3. **Branch** (for non-trivial work):
   ```bash
   git checkout -b feature/<short-name>
   ```

4. **Make changes**. Respect:
   - [AGENTS.md](../AGENTS.md) R1–R12 (Windows hardening, stdlib-only Python, no AI commit attribution, etc.)
   - [docs/conventions.md](conventions.md) (style, imports, naming)
   - **R11 anti-over-engineering** — push back on daemons, schtasks, watchers, etc.

5. **Test** (once `personal-os-server/tests/` exists in Phase 1):
   ```bash
   cd personal-os-server
   python3 -m unittest tests -v
   ```

6. **Smoke-test installer** (Phase 2+):
   ```bash
   python3 installer/install-personal-os.py --yes --prefix /tmp/personal-os-test-$(date +%s) --skip-smoke
   ```

7. **Validate JSON**:
   ```bash
   python3 -c "import json; json.load(open('templates/.vscode/mcp.json'))"
   ```

8. **Commit**:
   ```bash
   git add <files>
   git commit -m "Add <thing>"   # NO Co-Authored-By; subject < 80 chars
   ```

9. **PR** (when scope warrants):
   ```bash
   git push -u origin feature/<short-name>
   gh pr create --title "Add X" --body "..."
   ```

## What to NOT do

- Don't add pip deps (`requirements.txt`, `pyproject.toml` deps, `pip install`).
- Don't add `Co-Authored-By: Claude` to commits.
- Don't bypass git hooks (`--no-verify`) unless explicitly asked.
- Don't add background daemons / services / cron / schtasks (R11).
- Don't write to foundry's state files (R2).
- Don't push directly to `main` in multi-author scenarios.

## Cross-repo coordination (R12)

This project has a sibling: vs-code-foundry. Improvements in one often apply to the other. If you add:
- A new persona body shape
- A new MCP server module
- An installer feature
- A Windows hardening pattern

…consider whether it should be ported to/from foundry. Track in `cross-repo-review.md` (create when first opportunity arises).

## Release checklist (when v0.1.0 is ready)

- [ ] All Phase 1 exit criteria met (see [tasks.md](../tasks.md))
- [ ] Smoke test on a clean Win 11 Pro VM
- [ ] `python3 -m unittest tests -v` — all green
- [ ] `installer/verify-personal-os-setup.{sh,cmd,ps1}` — all G-checks pass
- [ ] `README.md` reflects current shipped feature set (not aspirational)
- [ ] `history.md` updated with this release's session arc
- [ ] `tasks.md` reflects what's done / next
- [ ] Tag: `git tag -a v0.1.0 -m "Initial release"`
- [ ] Push: `git push origin main --tags`

## See also

- [HANDOVER.md](../HANDOVER.md) — entry point for new sessions
- [AGENTS.md](../AGENTS.md) — full rules
- [docs/design.md](design.md) — design rationale
- [docs/conventions.md](conventions.md) — coding conventions
