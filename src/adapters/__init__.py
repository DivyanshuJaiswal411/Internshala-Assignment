"""
Adapters Layer - Implementations of domain ports.
"""
from src.adapters.excel_catalogue_repository import ExcelCatalogueRepository
from src.adapters.excel_farmer_reader import ExcelFarmerExtractReader
from src.adapters.matching_engine import MatchingEngineImpl
from src.adapters.report_generators import JsonReportGenerator, ExcelReportGenerator, HtmlReportGenerator

__all__ = [
    "ExcelCatalogueRepository",
    "ExcelFarmerExtractReader",
    "MatchingEngineImpl",
    "JsonReportGenerator",
    "ExcelReportGenerator",
    "HtmlReportGenerator",
]