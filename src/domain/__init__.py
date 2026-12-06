"""
Domain Layer - Core business logic, entities, and interfaces.
"""
from src.domain.entities import (
    ProductId,
    ItemCode,
    Price,
    Quantity,
    ProductName,
    CatalogueProduct,
    FarmerProduct,
    ProductUpdate,
    MatchCandidate,
    MatchResult,
    MatchStatus,
    ProductStatus,
)
from src.domain.interfaces import (
    CatalogueRepository,
    FarmerExtractReader,
    MatchingEngine,
    ReportGenerator,
    ConfigurationProvider,
    AppConfig,
)
from src.domain.exceptions import (
    ProductUpdaterError,
    ConfigurationError,
    DataValidationError,
    MatchingError,
    UnitMismatchError,
    FileProcessingError,
    ReportGenerationError,
)

__all__ = [
    # Entities
    "ProductId",
    "ItemCode",
    "Price",
    "Quantity",
    "ProductName",
    "CatalogueProduct",
    "FarmerProduct",
    "ProductUpdate",
    "MatchCandidate",
    "MatchResult",
    "MatchStatus",
    "ProductStatus",
    # Interfaces
    "CatalogueRepository",
    "FarmerExtractReader",
    "MatchingEngine",
    "ReportGenerator",
    "ConfigurationProvider",
    "AppConfig",
    # Exceptions
    "ProductUpdaterError",
    "ConfigurationError",
    "DataValidationError",
    "MatchingError",
    "UnitMismatchError",
    "FileProcessingError",
    "ReportGenerationError",
]