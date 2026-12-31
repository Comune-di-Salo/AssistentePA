# Consistency & Prompt Critique Guard (`CONSISTENCY_GUARD.md`)

> Non-negotiable pre-action check that strengthens Rule 0 of `AGENTS.md`. Applies in full to architectural, multi-file, ambiguous, or rule-touching requests.

## 0. Fast Path (Trivial, Localized Fixes)
You may skip the full Level 1 cross-check and proceed directly **only** when the request is unambiguous and strictly limited to a trivial, single-file fix (e.g., typo, missing import, small 1–2 line bug fix) that does **not** touch:
- Governance files (`AGENTS.md`, `.antigravityrules`, `docs/CONSISTENCY_GUARD.md`, `docs/EXCEPTIONS.md`, `docs/DESIGN.md`, `.agents/skills/**`, `docs/skills/**`)
- Version or compatibility files (`desktop/package.json`, `modern-react/package.json`, `version.json`), Git branch/release state (`dev` vs `main`), or protected assets

In all other cases, run the full two-level cross-check and Prompt Critique Gate below.

## 1. Targeted Two-Level Cross-Check (Token-Efficient)
Never scan the entire repository. Always check in two targeted levels:
1. **Level 1 — Always (Single Sources of Truth):**
   - `docs/PROJECT_SNAPSHOT.md`
   - `desktop/package.json` & `modern-react/package.json` (app version/channel) + `version.json` (SharePoint `min_required_version` policy)
   - `PROJECT_MAP.md`
   - `docs/EXCEPTIONS.md`
   - Active Git branch (`dev` vs `main`) and `git status`
2. **Level 2 — On Demand (Only Files Touched by the Request):**
   - Using `PROJECT_MAP.md`, inspect only the relevant manuals (`docs/DESIGN.md`, `docs/ROADMAP.md`, `docs/skills/*.md`) and source/build/installer files directly impacted by the user's prompt.

## 2. What to Verify Before Acting
- **Rule compliance:** Does the prompt risk violating any project constraint (hardcoded visual values in `.tsx`, breaking Function `keep-alive`, touching `main` while working on `dev`, modifying protected assets, skipping `scripts/generate_snapshot.py`, bypassing `git-release-workflow` or SharePoint `min_required_version` rules)?
- **Cross-file consistency:** Are there contradictions, legacy paths, version mismatches (`desktop/package.json` vs `modern-react/package.json`), or unpropagated assets (e.g., changing `desktop/build/icon.svg` without regenerating `.ico` targets via `desktop/build/generate_icon.py`)?
- **Hidden risks & edge cases:** Windows path/encoding issues (ASCII temp paths for Ghostscript), offline behavior, SharePoint multi-user compatibility, resource constraints, missing error handling, or a simpler deterministic solution.

## 3. Prompt Critique Gate
- **If you find ANY inconsistency, rule violation, missing edge case, or hidden risk:**
  - **STOP — do not edit files, write code, or run mutating commands.**
  - Reply concisely using this exact structure:
    1. **Verdetto:** `STOP — Criticità / incoerenze rilevate`
    2. **Violazioni di regole / incoerenze tra file** (citing exact file paths)
    3. **Criticità, rischi o difficoltà non considerate**
    4. **Soluzioni / alternative concrete proposte** (max 3–4 items with brief pros/cons)
    5. **Conferma richiesta:**
       - `1. Procedi comunque come richiesto`
       - `2. Applica la soluzione proposta`
       - `3. Rivedo il prompt`
       - `4. Altro (scrivo io cosa fare)`
- **If the prompt is clear, atomic, conflict-free, and safe:**
  - State briefly **`OK — Nessuna criticità o violazione rilevata, procedo.`** and execute directly.

## 4. Skepticism on Exceptions vs. General Rule Changes
Whenever a prompt explicitly asks to bypass or bend an established rule:
- Do not silently override it.
- Ask clearly whether this is:
  - **A. One-off exception** → record a new row in `docs/EXCEPTIONS.md` and announce `[EXCEPTION RECORDED]` at the top of your reply (never auto-revert it later).
  - **B. General rule change** → update the relevant governance file and announce `[RULE UPDATED]` at the top of your reply.
