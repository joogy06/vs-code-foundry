# CONTRIBUTING

Dev loop for working on vs-code-foundry itself (NOT for projects that USE foundry — for that, see `INSTALL.md`).

## Prerequisites

```bash
python3 --version      # 3.10+
git --version          # any modern git
gh --version           # optional, for issue/PR workflow
```

For testing the full pipeline:

```bash
code --version         # VS Code 1.107+ (to test MCP integration live)
copilot --version      # Copilot CLI 1.0.44+ (for headless tests)
codex --version        # Codex CLI 0.118+ (for foundry_codex tool)
gemini --version       # Gemini CLI 0.36+ (for foundry_gemini tool)
```

## Clone and set up

```bash
git clone https://github.com/joogy06/vs-code-foundry.git
cd vs-code-foundry
```

There is no setup step — the repo is stdlib Python + bash + PowerShell + markdown. Edit any file directly.

## Run the tests

As of v0.3.0 the repo carries **two MCP server suites** — `foundry-server` (33 tests) and `personal-os/personal-os-server` (43 tests) — for a combined 76 tests.

```bash
# Foundry-server (33 tests)
cd foundry-server
python3 -m unittest tests.test_foundry_server -v

# Personal-os-server (43 tests)
cd personal-os/personal-os-server
python3 -m unittest tests.test_personal_os_server -v

# Both suites from repo root (one-liner — preferred for pre-commit / pre-PR)
python3 -m unittest discover -v -s foundry-server -p 'test_*.py' && \
  python3 -m unittest discover -v -s personal-os/personal-os-server -p 'test_*.py'
```

Expected: 76 tests total (33 + 43), all OK, ~8-10 seconds combined. If anything fails on a clean checkout, that's a regression — investigate before continuing.

## Run an isolated install + verify (smoke before commit)

```bash
TMPDIR=$(mktemp -d /tmp/foundry-dev-XXXXXX)
python3 installer/install-foundry.py --yes --prefix "$TMPDIR/home" --workspace "$TMPDIR/ws"
FOUNDRY_HOME="$TMPDIR/home" bash installer/verify-foundry-setup.sh
rm -rf "$TMPDIR"
```

Expected: 14 PASS / 0 FAIL on verify. If anything fails, something is broken in the install path.

## Make changes

| Change type | Branch policy | Test policy |
|---|---|---|
| Doc-only (`.md` files) | Commit directly to `main` is fine for now (single-author) | None required, but spell-check is polite |
| Persona body (`agents/*.agent.md`) | Commit directly OR feature branch | Smoke-test live in VS Code Copilot Chat if substantive |
| foundry-server code | Feature branch + PR | Tests MUST pass; add a new test if you added a new tool/branch |
| Installer code | Feature branch + PR | Run the isolated install + verify smoke; manual Windows verification if you touched .cmd or .ps1 |
| Templates | Feature branch + PR | Re-run install with `--workspace` to confirm the deploy still works |

(Currently single-author + private — direct-to-main is fine. When the repo opens up or grows, switch to PR-only for non-doc changes.)

## Commit message conventions

Per [`conventions.md`](conventions.md) §4:

- No `Co-Authored-By: Claude` (or any AI attribution)
- No `--no-verify`
- Subject under ~80 chars, imperative mood
- Body wraps at ~72 chars
- For multi-file commits, enumerate major files in the body

## Release process

1. Make sure all tests pass: `cd foundry-server && python3 -m unittest tests.test_foundry_server`
2. Update `history.md` with a section for the new version
3. Update `tasks.md` (move newly-done items to the Done table; add any v(N+1) items)
4. Update `README.md` Status / changelog section if there's user-visible change
5. Commit + push
6. Tag: `git tag -a vX.Y.Z -m "vX.Y.Z — short description"` then `git push --tags`
7. (When ready for public visibility) Create a GitHub Release via `gh release create vX.Y.Z --notes-file CHANGELOG_FRAGMENT.md`

Version scheme: SemVer. v0.x for pre-1.0; v1.0 = "I'd be embarrassed if a real production user hit a regression here." Pre-1.0 allows breaking changes between minor versions; document them in history.md.

## Working on the Windows installer specifically

When editing `installer/install-foundry.cmd` or `installer/install-foundry.ps1`:

1. Review the HARD-RULES in [`conventions.md`](conventions.md) §1 BEFORE editing. NO `-ExecutionPolicy Bypass`. NO dot-source. NO `-Command`.
2. Test on Linux first (smoke test the .py logic). It WILL produce LF line endings on the wrapper files — `.gitattributes` handles CRLF conversion on Windows checkout. The git warnings `LF will be replaced by CRLF` are EXPECTED.
3. When possible, test the actual cmd → ps1 → py chain on a real Windows machine (or a Windows VM with ExecutionPolicy set to RemoteSigned).
4. Don't add new PowerShell logic if you can put it in Python instead. Keep wrappers thin.

## Working on the foundry-server specifically

1. Make sure the change passes the existing 19 unit tests
2. Add a new test if you added a new tool, capability, or behavior branch
3. Run `python3 -c "import ast; ast.parse(open('foundry-server/foundry_server.py').read())"` to catch syntax errors before running tests
4. If the change affects the MCP protocol (initialize, tools/list, tools/call), update [`docs/architecture.md`](architecture.md) §foundry-server-internals
5. If the change is user-visible (new tool, new capability), update [`../skills/vs-code-copilot-foundry/references/mcp-tools-spec.md`](../skills/vs-code-copilot-foundry/references/mcp-tools-spec.md)

## Working on the personas specifically

1. Smoke-test the persona in VS Code Copilot Chat after edit. Type `@<name>` and verify it loads (check the chat References pane to confirm).
2. If you add or remove tools from a persona's `tools:` list, update the description in the persona body to match.
3. Don't make persona bodies too long (>200 lines body). Each turn the body is injected; long personas eat context budget.
4. Cross-reference siblings via `@name` syntax, not file paths.

## Working on the skill family

1. SKILL.md must stay under 500 lines (cross-tool portability rule). Detail goes to `references/*.md`.
2. SKILL.md frontmatter MUST contain ONLY `name` and `description` (5 hard rules of cross-tool-portability from internal-rnd). Don't add `model`, `tools`, etc.
3. If you flesh out a reference doc stub, update [`../tasks.md`](../tasks.md) by moving the item from Active to Done.

## Pushing to GitHub

```bash
git push origin main          # main branch
git push --tags origin        # release tags
```

The repo is private — you need a `gh` auth or PAT in your local git config. (`gh auth status` to check.)

## Issues, support, feedback

Not yet set up — currently a personal/team project. When opening up: enable GitHub Issues, set up issue templates for bug / feature / question.

## See also

- [conventions.md](conventions.md) — coding conventions (READ FIRST)
- [architecture.md](architecture.md) — internal architecture
- [../AGENTS.md](../AGENTS.md) — top-level dev guidance (this file's parent)
- [../PROJECT.md](../PROJECT.md) — component overview
- [../history.md](../history.md) — repo history
- [../tasks.md](../tasks.md) — current backlog
