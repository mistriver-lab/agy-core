# Minimal AGY Core Layer 2 Plugin Example

This minimal package shows how to extend `agy-core` **without modifying its source code**, using standard PEP 621 `entry_points`:

- `my_agy_plugin.py` → registers a custom CLI subcommand (`agy_core.plugins`)
- `my_agy_template.py` → registers a custom project template (`agy_core.templates`, compliant with `TemplatePluginProtocol`)

## Try It Locally

```bash
cd examples/minimal_plugin
pip install -e .

# 1. Run the injected CLI command
agy-gatekeeper hello --name Community

# 2. Verify both entry points against AGY Core's plugin contract
python -c "from agy_builder.plugin_contract import doctor_plugins; import json; print(json.dumps(doctor_plugins(), indent=2))"
```

Expected CLI output:

```text
👋 Hello, Community! Loaded via agy_core.plugins entry_points.
```

## Uninstall

```bash
pip uninstall agy-plugin-hello
```
