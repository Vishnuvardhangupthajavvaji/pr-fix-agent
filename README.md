# PR-Fix Agent
[![CI](https://github.com/Vishnuvardhangupthajavvaji/pr-fix-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Vishnuvardhangupthajavvaji/pr-fix-agent/actions/workflows/ci.yml)
An autonomous AI software engineering agent that triages bug reports, reproduces failures with targeted tests, generates minimal patches, and verifies fixes inside a hardened, read-only Docker sandbox.

## How It Works

`pr-fix-agent` runs a deterministic state machine over a target repository and PR diff:

```text
TRIAGE ──► REPRODUCE ──► PATCH ──► VERIFY
               ▲                      │
               └──── retry (≤ 3x) ────┘
```

1. **TRIAGE** — Fetches the PR diff through a read-only, secret-redacting Git gateway and determines whether the issue is fixable within policy bounds.
2. **REPRODUCE** — Generates a focused `pytest` reproduction test (`test_diff`) designed to fail on the buggy commit.
3. **PATCH** — Generates a minimal source fix (`fix_diff`) scoped to the relevant files.
4. **VERIFY** — Applies both patches in an isolated, network-disabled Docker container and verifies:
   - The reproduction test **fails** before the fix (`reproduced: true`).
   - The reproduction test **passes** after the fix (`target_passed: true`).
   - The full test suite passes (`suite_passed: true`).
   - `ruff check`, `ruff format --check`, and `mypy` all pass (`lint_passed: true`).

If verification fails, the agent retries up to 3 times before escalating with full diagnostic logs.

## Key Engineering Highlights

- **Hardened Docker Sandbox:** Runs untrusted patches with networking disabled, a read-only root/worktree mount, non-root execution, strict container timeouts, and `/tmp`-redirected tool caches (`pytest`, `ruff`, `mypy`).
- **Policy & Secret Guards:** Gateway-backed `git diff` filters forbidden paths, blocks symlink/traversal escapes, enforces patch size limits, and redacts secrets from diffs and logs.
- **Resilient LLM Integration:** Built on the Google Gemini API (`gemini-3.5-flash-lite` by default, overridable via `PR_FIX_MODEL`) with 120s timeouts, exponential backoff retries (`429`/`503`/`504`), Markdown fence stripping, and strict Pydantic schema validation.
- **LLM-Safe Patch Application:** Uses `git apply --recount` and trailing-newline normalization to handle miscounted LLM hunk headers reliably.
- **Live Terminal Progress:** Zero-dependency `stderr` elapsed-time indicator for interactive terminals that degrades cleanly to static logs in CI.

## Quick Start

### Prerequisites
- Python 3.12+
- Docker Desktop (running)
- A Google Gemini API key (`GEMINI_API_KEY`)

### 1. Install
```bash
git clone [https://github.com/Vishnuvardhangupthajavvaji/pr-fix-agent.git](https://github.com/Vishnuvardhangupthajavvaji/pr-fix-agent.git)
cd pr-fix-agent
python -m venv .venv

# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -e ".[dev]"
```

### 2. Build the Sandbox Image
```bash
docker build -t pr-fix-sandbox:latest -f docker/Dockerfile.sandbox .
```

### 3. Run an Analysis
```bash
# Set your Gemini API key (and optional model override)
set GEMINI_API_KEY=your_api_key_here
# set PR_FIX_MODEL=gemini-3.5-flash-lite

python -m agent.cli analyze \
  --repo ../demo-bug-repo \
  --base-sha <BASE_SHA> \
  --head-sha <HEAD_SHA> \
  --task "calc.add(2, 3) returns -1 instead of 5. Fix add() in src/calc.py." \
  --output report.json \
  --image pr-fix-sandbox:latest \
  --skills skills.yaml
```

### Example Output (`report.json`)
```json
{
  "state": "ready",
  "summary": "verification passed",
  "fix_diff": "diff --git a/src/calc.py b/src/calc.py\n--- a/src/calc.py\n+++ b/src/calc.py\n@@ -1,2 +1,2 @@\n def add(a: int, b: int) -> int:\n-    return a - b\n+    return a + b\n",
  "verification": {
    "reproduced": true,
    "target_passed": true,
    "suite_passed": true,
    "lint_passed": true
  }
}
```

## Development & Quality Checks

```bash
pytest -q
ruff check .
ruff format --check .
mypy src
```

## Tech Stack

`Python` · `Google Gemini API` · `Docker` · `Pydantic` · `pytest` · `Ruff` · `mypy`