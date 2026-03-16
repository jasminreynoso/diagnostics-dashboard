"""Diagnostics runtime context container."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from diagnostics.config import DiagnosticsConfig
from diagnostics.storage import DiagnosticsStorage


@dataclass(frozen=True)
class DiagnosticsContext:
    """Shared context for diagnostics pipeline runs."""

    storage: Optional[DiagnosticsStorage]
    config: DiagnosticsConfig

    @classmethod
    def from_env(cls, db_path: Optional[str] = None) -> "DiagnosticsContext":
        """Build context from environment configuration."""
        config = DiagnosticsConfig.from_env()
        storage = DiagnosticsStorage(db_path) if db_path else None
        return cls(storage=storage, config=config)
