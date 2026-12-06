"""
Use Case: Match farmer products to catalogue products.
Orchestrates the matching algorithm with business rules.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Sequence, List, Optional
import logging

from src.domain import (
    FarmerProduct,
    CatalogueProduct,
    MatchResult,
    MatchCandidate,
    MatchStatus,
    MatchingEngine,
    AppConfig,
    MatchingError,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MatchProductsRequest:
    """Input for match products use case."""
    farmer_products: Sequence[FarmerProduct]
    catalogue_products: Sequence[CatalogueProduct]
    config: AppConfig


@dataclass(frozen=True)
class MatchProductsResponse:
    """Output from match products use case."""
    results: Sequence[MatchResult]
    summary: "MatchSummary"


@dataclass(frozen=True)
class MatchSummary:
    """Summary statistics for matching."""
    total_farmer: int
    matched: int
    ambiguous: int
    unmatched: int
    errors: int


class MatchProductsUseCase:
    """
    Use Case: Match farmer products to catalogue.

    Business Rules:
    - Minimum threshold for auto-match (configurable)
    - Ambiguity detection when top 2 scores are too close
    - Category-aware matching for disambiguation
    - All farmer products must have a result (matched/ambiguous/unmatched)
    """

    def __init__(self, matching_engine: MatchingEngine, config: AppConfig):
        self._engine = matching_engine
        self._config = config

    def execute(self, request: MatchProductsRequest) -> MatchProductsResponse:
        logger.info(f"Matching {len(request.farmer_products)} farmer products "
                    f"against {len(request.catalogue_products)} catalogue products")

        # Delegate to matching engine
        results = self._engine.match(
            request.farmer_products,
            request.catalogue_products
        )

        # Validate all farmer products got a result
        farmer_names = {fp.product_name.raw for fp in request.farmer_products}
        result_names = {r.farmer_product.product_name.raw for r in results}
        missing = farmer_names - result_names
        if missing:
            raise MatchingError(f"Missing results for: {missing}")

        # Build summary
        summary = MatchSummary(
            total_farmer=len(request.farmer_products),
            matched=sum(1 for r in results if r.status == MatchStatus.MATCHED),
            ambiguous=sum(1 for r in results if r.status == MatchStatus.AMBIGUOUS),
            unmatched=sum(1 for r in results if r.status == MatchStatus.UNMATCHED),
            errors=sum(1 for r in results if r.status == MatchStatus.ERROR),
        )

        logger.info(f"Matching complete: {summary.matched} matched, "
                    f"{summary.ambiguous} ambiguous, {summary.unmatched} unmatched")

        return MatchProductsResponse(results=results, summary=summary)