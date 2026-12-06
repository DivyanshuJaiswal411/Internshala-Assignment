"""
Infrastructure: Configuration Management.
Loads settings from environment, file, or defaults.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import os
import json
import logging

from src.domain import AppConfig, ConfigurationProvider, ConfigurationError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FileConfig:
    """File-based configuration."""
    catalogue_path: str
    farmer_extract_path: str
    output_dir: str
    output_formats: tuple = ("xlsx", "json", "html")


class ConfigLoader:
    """Loads configuration from multiple sources with precedence."""

    DEFAULT_CONFIG = AppConfig()

    @classmethod
    def from_env(cls) -> AppConfig:
        """Load config from environment variables."""
        return AppConfig(
            matching_threshold=float(os.getenv("MATCHING_THRESHOLD", cls.DEFAULT_CONFIG.matching_threshold)),
            ambiguity_margin=float(os.getenv("AMBIGUITY_MARGIN", cls.DEFAULT_CONFIG.ambiguity_margin)),
            output_formats=tuple(os.getenv("OUTPUT_FORMATS", "xlsx,json,html").split(",")),
            backup_original=os.getenv("BACKUP_ORIGINAL", "true").lower() == "true",
            validate_units=os.getenv("VALIDATE_UNITS", "true").lower() == "true",
            log_level=os.getenv("LOG_LEVEL", cls.DEFAULT_CONFIG.log_level),
        )

    @classmethod
    def from_file(cls, path: str | Path) -> AppConfig:
        """Load config from JSON file."""
        path = Path(path)
        if not path.exists():
            raise ConfigurationError(f"Config file not found: {path}")

        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        return AppConfig(
            matching_threshold=data.get("matching_threshold", cls.DEFAULT_CONFIG.matching_threshold),
            ambiguity_margin=data.get("ambiguity_margin", cls.DEFAULT_CONFIG.ambiguity_margin),
            output_formats=tuple(data.get("output_formats", list(cls.DEFAULT_CONFIG.output_formats))),
            backup_original=data.get("backup_original", cls.DEFAULT_CONFIG.backup_original),
            validate_units=data.get("validate_units", cls.DEFAULT_CONFIG.validate_units),
            log_level=data.get("log_level", cls.DEFAULT_CONFIG.log_level),
        )

    @classmethod
    def from_file_or_env(cls, file_path: Optional[str | Path] = None) -> AppConfig:
        """Load from file if exists, otherwise environment."""
        if file_path:
            path = Path(file_path)
            if path.exists():
                logger.info(f"Loading config from {path}")
                return cls.from_file(path)

        logger.info("Loading config from environment")
        return cls.from_env()


class PathResolver:
    """Resolves input/output paths with sensible defaults."""

    def __init__(self, base_dir: str | Path = "."):
        self._base_dir = Path(base_dir).resolve()

    def resolve_catalogue(self, name: str = "Product Details XL.xls") -> Path:
        """Find catalogue file."""
        candidates = [
            self._base_dir / name,
            self._base_dir / "data" / name,
            self._base_dir / "input" / name,
        ]
        for c in candidates:
            if c.exists():
                return c
        raise FileNotFoundError(f"Catalogue file not found: {name}")

    def resolve_farmer_extract(self, name: str = "Farmer Extract XL.xls") -> Path:
        """Find farmer extract file."""
        candidates = [
            self._base_dir / name,
            self._base_dir / "data" / name,
            self._base_dir / "input" / name,
        ]
        for c in candidates:
            if c.exists():
                return c
        raise FileNotFoundError(f"Farmer extract file not found: {name}")

    def resolve_output_dir(self, name: str = "output") -> Path:
        """Get output directory, create if needed."""
        output_dir = self._base_dir / name
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir

    def output_paths(self, base_name: str = "Product Details XL Updated") -> dict[str, Path]:
        """Generate output file paths for all formats."""
        output_dir = self.resolve_output_dir()
        return {
            "catalogue_xlsx": output_dir / f"{base_name}.xlsx",
            "report_xlsx": output_dir / f"{base_name}_report.xlsx",
            "json": output_dir / f"{base_name}_report.json",
            "html": output_dir / f"{base_name}_report.html",
        }