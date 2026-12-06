"""
Domain Interfaces (Ports) - Abstract contracts for adapters.
Following Hexagonal Architecture: core depends on abstractions, not concretions.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Protocol, Optional, Sequence
from dataclasses import dataclass

from src.domain.entities import (
    CatalogueProduct,
    FarmerProduct,
    MatchResult,
    ProductUpdate,
    ItemCode,
    ProductId,
)


class CatalogueRepository(Protocol):
    """Port: Read/write catalogue products."""

    def load_all(self) -> Sequence[CatalogueProduct]:
        """Load all products from source."""
        ...

    def save_all(self, products: Sequence[CatalogueProduct]) -> None:
        """Persist all products to destination."""
        ...

    def find_by_item_code(self, item_code: ItemCode) -> Optional[CatalogueProduct]:
        """Find product by item code."""
        ...


class FarmerExtractReader(Protocol):
    """Port: Read farmer extract data."""

    def read(self) -> Sequence[FarmerProduct]:
        """Read all farmer products."""
        ...


class MatchingEngine(Protocol):
    """Port: Product matching algorithm."""

    def match(
        self,
        farmer_products: Sequence[FarmerProduct],
        catalogue_products: Sequence[CatalogueProduct]
    ) -> Sequence[MatchResult]:
        """Match farmer products to catalogue."""
        ...


class ReportGenerator(Protocol):
    """Port: Generate matching/update reports."""

    def generate(
        self,
        match_results: Sequence[MatchResult],
        updates: Sequence[ProductUpdate]
    ) -> bytes:
        """Generate report as bytes."""
        ...


class ConfigurationProvider(Protocol):
    """Port: Application configuration."""

    @property
    def matching_threshold(self) -> float:
        """Minimum combined score for auto-match."""
        ...

    @property
    def ambiguity_margin(self) -> float:
        """Max gap between top 2 matches for ambiguity."""
        ...

    @property
    def output_formats(self) -> Sequence[str]:
        """Output formats to generate."""
        ...


@dataclass(frozen=True)
class AppConfig:
    """Immutable application configuration."""
    matching_threshold: float = 0.65
    ambiguity_margin: float = 0.15
    output_formats: tuple = ("xlsx", "json", "html")
    backup_original: bool = True
    validate_units: bool = True
    log_level: str = "INFO"

    def __post_init__(self):
        if not 0 < self.matching_threshold <= 1:
            raise ValueError("matching_threshold must be in (0, 1]")
        if not 0 < self.ambiguity_margin <= 1:
            raise ValueError("ambiguity_margin must be in (0, 1]")