"""
Adapter: Excel Catalogue Repository.
Implements CatalogueRepository port using pandas/openpyxl.
"""
from __future__ import annotations
from typing import Sequence, Optional
from pathlib import Path
import pandas as pd
import logging

from src.domain import (
    CatalogueRepository,
    CatalogueProduct,
    ItemCode,
    Price,
    Quantity,
    ProductName,
    ProductId,
    ProductStatus,
    DataValidationError,
    FileProcessingError,
)

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = [
    'product_id', 'parent_product_name', 'child_product_name', 'item_code',
    'price', 'mrp_price', 'stock', 'quantity', 'unit', 'type',
    'Category', 'Sub-category', 'Brand', 'Status'
]

COLUMN_MAP = {
    'product_id': 'product_id',
    'parent_product_name': 'parent_product_name',
    'child_product_name': 'child_product_name',
    'item_code': 'item_code',
    'price': 'price',
    'mrp_price': 'mrp',
    'stock': 'stock',
    'quantity': 'quantity',
    'unit': 'quantity_unit',
    'type': 'product_type',
    'Category': 'category',
    'Sub-category': 'sub_category',
    'Brand': 'brand',
    'Status': 'status',
}


class ExcelCatalogueRepository:
    """
    Adapter for reading/writing product catalogue from/to Excel.
    Handles data validation, type conversion, and error reporting.
    """

    def __init__(self, file_path: str | Path, backup: bool = True):
        self._file_path = Path(file_path)
        self._backup = backup
        self._backup_path = None

    def load_all(self) -> Sequence[CatalogueProduct]:
        """Load all products from Excel file."""
        logger.info(f"Loading catalogue from {self._file_path}")

        if not self._file_path.exists():
            raise FileProcessingError(f"Catalogue file not found: {self._file_path}", str(self._file_path))

        try:
            df = pd.read_excel(self._file_path)
        except Exception as e:
            raise FileProcessingError(f"Failed to read Excel file: {e}", str(self._file_path), e)

        # Validate columns
        missing = set(REQUIRED_COLUMNS) - set(df.columns)
        if missing:
            raise DataValidationError(f"Missing required columns: {missing}")

        # Create backup if enabled
        if self._backup:
            self._create_backup()

        products = []
        errors = []

        for idx, row in df.iterrows():
            try:
                product = self._row_to_product(row, idx)
                products.append(product)
            except Exception as e:
                errors.append(f"Row {idx}: {e}")
                logger.warning(f"Skipping row {idx}: {e}")

        if errors:
            logger.warning(f"Loaded {len(products)} products, {len(errors)} rows had errors")
            if len(products) == 0:
                raise DataValidationError("No valid products loaded", details=errors)

        logger.info(f"Successfully loaded {len(products)} catalogue products")
        return products

    def save_all(self, products: Sequence[CatalogueProduct]) -> None:
        """Save all products to Excel file."""
        logger.info(f"Saving {len(products)} products to {self._file_path}")

        rows = [self._product_to_row(p) for p in products]
        df = pd.DataFrame(rows, columns=REQUIRED_COLUMNS)

        try:
            df.to_excel(self._file_path, index=False, engine='openpyxl')
        except Exception as e:
            raise FileProcessingError(f"Failed to write Excel file: {e}", str(self._file_path), e)

        logger.info(f"Successfully saved catalogue to {self._file_path}")

    def find_by_item_code(self, item_code: ItemCode) -> Optional[CatalogueProduct]:
        """Find product by item code (loads all if not cached)."""
        products = self.load_all()
        for p in products:
            if p.item_code.value == item_code.value:
                return p
        return None

    def _create_backup(self) -> None:
        """Create timestamped backup of original file."""
        from datetime import datetime
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._backup_path = self._file_path.with_stem(f"{self._file_path.stem}_backup_{timestamp}")
        import shutil
        shutil.copy2(self._file_path, self._backup_path)
        logger.info(f"Created backup: {self._backup_path}")

    def _row_to_product(self, row: pd.Series, row_idx: int) -> CatalogueProduct:
        """Convert DataFrame row to CatalogueProduct entity."""
        # Handle NaN values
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

        # Parse status
        status_str = safe_str(row['Status'], 'Enabled')
        try:
            status = ProductStatus(status_str)
        except ValueError:
            status = ProductStatus.ENABLED

        return CatalogueProduct(
            item_code=ItemCode(safe_str(row['item_code'])),
            parent_product_name=ProductName(safe_str(row['parent_product_name'])),
            child_product_name=ProductName(safe_str(row['child_product_name'])),
            price=Price(safe_float(row['price'])),
            mrp=Price(safe_float(row['mrp_price'])),
            stock=safe_int(row['stock']),
            quantity=Quantity(
                value=safe_float(row['quantity']),
                unit=safe_str(row['unit'], 'pcs')
            ),
            product_type=safe_str(row['type']),
            category=safe_str(row['Category']),
            sub_category=safe_str(row['Sub-category']),
            brand=safe_str(row['Brand']),
            status=status,
            product_id=ProductId(safe_str(row['product_id'], str(row_idx)))
        )

    def _product_to_row(self, product: CatalogueProduct) -> dict:
        """Convert CatalogueProduct to DataFrame row."""
        return {
            'product_id': product.product_id.value,
            'parent_product_name': product.parent_product_name.raw,
            'child_product_name': product.child_product_name.raw,
            'item_code': product.item_code.value,
            'price': product.price.amount,
            'mrp_price': product.mrp.amount,
            'stock': product.stock,
            'quantity': product.quantity.value,
            'unit': product.quantity.unit,
            'type': product.product_type,
            'Category': product.category,
            'Sub-category': product.sub_category,
            'Brand': product.brand,
            'Status': product.status.value,
        }