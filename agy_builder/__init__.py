"""
Antigravity 2.0 & Gemini Project Builder Package
"""
from .host_radar import HostEnvironmentInspector, UpdateRadar, FleetDoctor
from .upgrader import ProjectUpgrader
from .generator import AntigravityProjectGenerator
from .snapshot_manager import SnapshotManager
from .expert_engine import (
    AssetFingerprinter,
    ExpertRegistry,
    ComplexityGate,
    DeliberationEngine,
    LessonsLearnedFeed,
    ExpertEngine,
    DomainType,
    ComplexityLevel
)

from .naming_scout import NamingScout, NamingProposal
from .retro_engine import RetroEngine
from .checkpointer import IncrementalCheckpointer

__version__ = "2.3.0"
__all__ = [
    "HostEnvironmentInspector",
    "UpdateRadar",
    "FleetDoctor",
    "ProjectUpgrader",
    "AntigravityProjectGenerator",
    "SnapshotManager",
    "AssetFingerprinter",
    "ExpertRegistry",
    "ComplexityGate",
    "DeliberationEngine",
    "LessonsLearnedFeed",
    "ExpertEngine",
    "DomainType",
    "ComplexityLevel",
    "NamingScout",
    "NamingProposal",
    "RetroEngine",
    "IncrementalCheckpointer"
]

