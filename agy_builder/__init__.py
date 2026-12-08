"""
Antigravity 2.0 & Gemini Project Builder Package (PEP 562 Lazy Exports)
"""
import importlib
from typing import Any

__version__ = "2.3.0"

_LAZY_EXPORTS = {
    "HostEnvironmentInspector": (".host_radar", "HostEnvironmentInspector"),
    "UpdateRadar": (".host_radar", "UpdateRadar"),
    "FleetDoctor": (".host_radar", "FleetDoctor"),
    "ProjectUpgrader": (".upgrader", "ProjectUpgrader"),
    "AntigravityProjectGenerator": (".generator", "AntigravityProjectGenerator"),
    "SnapshotManager": (".snapshot_manager", "SnapshotManager"),
    "AssetFingerprinter": (".expert_engine", "AssetFingerprinter"),
    "ExpertRegistry": (".expert_engine", "ExpertRegistry"),
    "ComplexityGate": (".expert_engine", "ComplexityGate"),
    "DeliberationEngine": (".expert_engine", "DeliberationEngine"),
    "LessonsLearnedFeed": (".expert_engine", "LessonsLearnedFeed"),
    "ExpertEngine": (".expert_engine", "ExpertEngine"),
    "DomainType": (".expert_engine", "DomainType"),
    "ComplexityLevel": (".expert_engine", "ComplexityLevel"),
    "NamingScout": (".naming_scout", "NamingScout"),
    "NamingProposal": (".naming_scout", "NamingProposal"),
    "RetroEngine": (".retro_engine", "RetroEngine"),
    "IncrementalCheckpointer": (".checkpointer", "IncrementalCheckpointer"),
}

__all__ = list(_LAZY_EXPORTS.keys())


def __getattr__(name: str) -> Any:
    spec = _LAZY_EXPORTS.get(name)
    if spec is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod = importlib.import_module(spec[0], __name__)
    val = getattr(mod, spec[1])
    globals()[name] = val
    return val
