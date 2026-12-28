# Agent guidance

## Before editing

- Read [ARCHITECTURE.md](ARCHITECTURE.md) for every task.
- Read [UI_PRINCIPLES.md](UI_PRINCIPLES.md) before UI work.
- Read [RULES.md](RULES.md) before changing gameplay or chip accounting.
- Read [TESTING.md](TESTING.md) to choose verification for the change.
- Inspect the affected code, tests, and current diff before editing.

## Scope

- Make only the requested change and directly necessary supporting changes.
- Obtain user approval before unrelated fixes, refactors, cleanup, or redesigns.
- If a broader change is necessary, explain why and get approval first.
- Preserve existing user changes. Do not commit unless requested.

## Implementation

- Follow existing patterns; keep functions focused and dependencies minimal.
- Use Python type annotations and Ruff formatting.
- Keep the engine independent of networking, storage, and UI.
- Use the project virtual environment. Test with disposable databases.
- Preserve saved games and credentials; keep runtime files out of Git.

## Text and documentation

- Keep responses, documentation, comments, and UI text concise.
- Explain only what helps someone act or understand a non-obvious decision.
- Give each fact one home; link to it instead of repeating it.
- Update relevant guidance when the requested change makes it inaccurate.
- Do not append task diaries, old designs, or routine test results to docs.

## Completion

- Run checks appropriate to the change; inspect UI changes visually.
- For documentation-only edits, check links and the diff; app tests are unnecessary.
- Report the change, verification, and any remaining limitation briefly.
- Claim passing tests only when actually run; distinguish skips and blocked checks.
