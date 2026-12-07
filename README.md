# AGY Core

Cross-platform runtime guardrails, 5-stage lifecycle hooks, lightweight file locks, atomic snapshots, and enclave bus substrate for agentic coding workflows.

## Key Capabilities

- **5-Stage Lifecycle Hooks (`agy_builder.global_hook_engine` + `agy_hook_shim.py`)**: Fail-open hook shim with `SessionStart`, `PreInvocation`, `PreToolUse`, `PostInvocation`, and `Stop` circuit breakers.
- **Zero-Dependency Runtime Primitives**: Cross-platform `file_lock` (Windows + POSIX), `atomic_fs`, unified `SubstratePaths`, and `fast_json`.
- **Snapshot & Rollback (`snapshot_manager.py`)**: File-level atomic snapshots and instant rollback before upgrades or refactors.
- **AST Anti-Hypocrisy & Portability Gates**: Detects silent exception swallowing (`except: pass`) and hardcoded local user paths before code lands.
- **Fork Scout (`fork_scout.py`)**: Inspect community forks via Git diff + AST symbol delta, run them safely in isolated `git worktree` sandboxes, and cherry-pick improvements cleanly.
- **Microkernel & Enclave Bus (`agy_os`)**: Strong-typed cross-project contracts, centralized token meter, and sentinel checks.

## Quick Start

```bash
git clone <your-repo-url>
cd agy-core
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

Run core verification gates:

```bash
python -m agy_builder.gatekeeper audit-code
pytest tests/test_fork_scout_and_portability.py tests/test_opensource_sync.py -v
pytest -m "not slow and not real_bus" -q
```

Inspect a community fork branch before adopting changes:

```bash
python -m agy_builder.gatekeeper fork-inspect main fork_remote/main
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). All PRs run AST anti-hypocrisy, portability leak checks, and cross-platform pytest in GitHub Actions.

## License

MIT — see [LICENSE](LICENSE).
