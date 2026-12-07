---
trigger: always_on
---
# AGY Core Engineering Rules

- **Zero-Dependency Core**: Keep `agy_builder/` and `agy/` on Python stdlib only.
- **No Hardcoded User Paths**: Always resolve paths via `agy_builder.substrate_paths`.
- **Anti-Hypocrisy**: Never swallow exceptions silently (`except: pass`); run `python -m agy_builder.gatekeeper audit-code`.
- **Verification First**: Run targeted `pytest` after edits and release hooks via `hook-release`.
