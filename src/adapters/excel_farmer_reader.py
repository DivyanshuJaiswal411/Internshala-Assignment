"""
Adapter: Excel Farmer Extract Reader.
Implements FarmerExtractReader port using pandas.
"""
from __future__ import annotations
from typing import Sequence
from pathlib import Path
import pandas as pd
import logging

from src.domain import (
    FarmerExtractReader,
    FarmerProduct,
    ProductName,
    Price,
    Quantity,
    DataValidationError,
    FileProcessingError,
)

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = [
    'Product name', 'Product Category', 'Ordered Quantity',
    'Delivered Qnty', 'Unit', 'Cost Price', 'Pack Size',
    'Count of Pack', 'Sale Price', 'MRP'
]


class ExcelFarmerExtractReader:
    """
    Adapter for reading farmer extract from Excel file.
    Handles data validation and type conversion.
    """

    def __init__(self, file_path: str | Path):
        self._file_path = Path(file_path)

    def read(self) -> Sequence[FarmerProduct]:
        """Read all farmer products from Excel file."""
        logger.info(f"Reading farmer extract from {self._file_path}")

        if not self._file_path.exists():
            raise FileProcessingError(f"Farmer extract file not found: {self._file_path}", str(self._file_path))

        try:
            df = pd.read_excel(self._file_path)
        except Exception as e:
            raise FileProcessingError(f"Failed to read Excel file: {e}", str(self._file_path), e)

        # Validate columns
        missing = set(REQUIRED_COLUMNS) - set(df.columns)
        if missing:
            raise DataValidationError(f"Missing required columns in farmer extract: {missing}")

        products = []
        errors = []

        for idx, row in df.iterrows():
            try:
                product = self._row_to_product(row, idx)
                products.append(product)
            except Exception as e:
                errors.append(f"Row {idx}: {e}")
                logger.warning(f"Skipping farmer row {idx}: {e}")

        if errors:
            logger.warning(f"Read {len(products)} farmer products, {len(errors)} rows had errors")
            if len(products) == 0:
                raise DataValidationError("No valid farmer products loaded", details=errors)

        logger.info(f"Successfully read {len(products)} farmer products")
        return products

    def _row_to_product(self, row: pd.Series, row_idx: int) -> FarmerProduct:
        """Convert DataFrame row to FarmerProduct entity."""
        def safe_str(val, default=""):
            return str(val).strip() if pd.notna(val) else default

        def safe_float(val, default=0.0):
            try:
                return float(val) if pd.notna(val) else default
            except (ValueError, TypeError):
                return default

        def safe_int(val, default=0):
            try:
                return int(float(val)) if pd.notna(val) else default
            except (ValueError, TypeError):
                return default

        unit = safe_str(row['Unit'], 'pcs')
        delivered_qty_val = safe_float(row['Delivered Qnty'])

        return FarmerProduct(
            product_name=ProductName(safe_str(row['Product name'])),
            category=safe_str(row['Product Category']),
            ordered_qty=Quantity(
                value=safe_float(row['Ordered Quantity']),
                unit=unit
            ),
            delivered_qty=Quantity(
                value=delivered_qty_val,
                unit=unit
            ),
            unit=unit,
            cost_price=Price(safe_float(row['Cost Price'])),
            pack_size=safe_float(row['Pack Size']),
            pack_count=safe_int(row['Count of Pack']),
            sale_price=Price(safe_float(row['Sale Price'])),
            mrp=Price(safe_float(row['MRP']))
        )