"""
Use Case: Apply matched farmer data to catalogue products.
Orchestrates updates with audit trail.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Sequence, List, Optional
import logging

from src.domain import (
    CatalogueProduct,
    FarmerProduct,
    MatchResult,
    MatchStatus,
    ProductUpdate,
    AppConfig,
    UnitMismatchError,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UpdateProductsRequest:
    """Input for update products use case."""
    catalogue_products: Sequence[CatalogueProduct]
    match_results: Sequence[MatchResult]
    config: AppConfig


@dataclass(frozen=True)
class UpdateProductsResponse:
    """Output from update products use case."""
    updated_products: Sequence[CatalogueProduct]
    updates: Sequence[ProductUpdate]
    skipped: List["SkippedUpdate"]


@dataclass(frozen=True)
class SkippedUpdate:
    """Record of a skipped update with reason."""
    farmer_product_name: str
    reason: str
    match_status: MatchStatus


class UpdateProductsUseCase:
    """
    Use Case: Apply farmer extract updates to catalogue.

    Business Rules:
    - Only apply updates for MATCHED products
    - Overwrite Sale Price and MRP
    - Add Delivered Quantity to Stock
    - Validate unit consistency
    - Preserve all other fields
    - Generate audit trail for every change
    """

    def __init__(self, config: AppConfig):
        self._config = config

    def execute(self, request: UpdateProductsRequest) -> UpdateProductsResponse:
        logger.info(f"Processing {len(request.match_results)} match results for updates")

        # Build lookup for catalogue products by item code
        catalogue_by_code = {
            p.item_code.value: p for p in request.catalogue_products
        }

        updates = []
        skipped = []

        for match in request.match_results:
            if match.status != MatchStatus.MATCHED:
                skipped.append(SkippedUpdate(
                    farmer_product_name=match.farmer_product.product_name.raw,
                    reason=f"Match status: {match.status.value}",
                    match_status=match.status
                ))
                continue

            if match.best_match is None:
                skipped.append(SkippedUpdate(
                    farmer_product_name=match.farmer_product.product_name.raw,
                    reason="No best match candidate",
                    match_status=MatchStatus.ERROR
                ))
                continue

            catalogue_product = match.best_match.product
            farmer_product = match.farmer_product

            try:
                # Apply update (returns audit record)
                update = catalogue_product.update_from_farmer(
                    sale_price=farmer_product.sale_price,
                    mrp=farmer_product.mrp,
                    delivered_qty=farmer_product.delivered_qty
                )
                updates.append(update)
                logger.debug(f"Updated {catalogue_product.item_code.value}: {update.changes}")

            except (UnitMismatchError, ValueError) as e:
                logger.warning(f"Unit mismatch for {farmer_product.product_name.raw}: {e}")
                skipped.append(SkippedUpdate(
                    farmer_product_name=farmer_product.product_name.raw,
                    reason=str(e),
                    match_status=MatchStatus.ERROR
                ))

        # Return updated products (mutated in place)
        updated_products = list(catalogue_by_code.values())

        logger.info(f"Updates applied: {len(updates)} successful, {len(skipped)} skipped")

        return UpdateProductsResponse(
            updated_products=updated_products,
            updates=updates,
            skipped=skipped
        )