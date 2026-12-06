"""
Domain Exceptions - Custom exceptions for business logic errors.
"""
from __future__ import annotations
from typing import Optional


class ProductUpdaterError(Exception):
    """Base exception for product updater errors."""
    pass


class ConfigurationError(ProductUpdaterError):
    """Invalid configuration."""
    pass


class DataValidationError(ProductUpdaterError):
    """Input data failed validation."""

    def __init__(self, message: str, field: Optional[str] = None, row: Optional[int] = None):
        self.field = field
        self.row = row
        super().__init__(message)


class MatchingError(ProductUpdaterError):
    """Error during product matching."""
    pass


class UnitMismatchError(ProductUpdaterError):
    """Unit mismatch between catalogue and farmer data."""

    def __init__(self, catalogue_unit: str, farmer_unit: str, item_code: str):
        self.catalogue_unit = catalogue_unit
        self.farmer_unit = farmer_unit
        self.item_code = item_code
        super().__init__(
            f"Unit mismatch for {item_code}: catalogue={catalogue_unit}, farmer={farmer_unit}"
        )


class FileProcessingError(ProductUpdaterError):
    """Error reading/writing files."""

    def __init__(self, message: str, file_path: Optional[str] = None, cause: Optional[Exception] = None):
        self.file_path = file_path
        self.cause = cause
        super().__init__(message)


class ReportGenerationError(ProductUpdaterError):
    """Error generating reports."""
    pass