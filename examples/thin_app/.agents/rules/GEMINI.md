---
trigger: always_on
---
# Thin App (Layer 3) Rules

- Keep business logic inside `app.py`; delegate lifecycle commands to `agy-core` via `manage.py`.
- Tune per-repo hook behavior declaratively in `.agents/hook_policy.json`.
