"""
Use Case: Generate matching and update reports.
Orchestrates report generation in multiple formats.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Sequence, Dict, List
import logging

from src.domain import (
    MatchResult,
    ProductUpdate,
    ReportGenerator,
    AppConfig,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GenerateReportsRequest:
    """Input for generate reports use case."""
    match_results: Sequence[MatchResult]
    updates: Sequence[ProductUpdate]
    config: AppConfig


@dataclass(frozen=True)
class GenerateReportsResponse:
    """Output from generate reports use case."""
    reports: Dict[str, bytes]  # format -> content


class GenerateReportsUseCase:
    """
    Use Case: Generate reports in multiple formats.

    Business Rules:
    - Generate all configured output formats
    - Include summary, details, and audit trail
    - Human-readable and machine-readable formats
    """

    def __init__(self, generators: Dict[str, ReportGenerator]):
        self._generators = generators

    def execute(self, request: GenerateReportsRequest) -> GenerateReportsResponse:
        logger.info(f"Generating reports in formats: {request.config.output_formats}")

        reports = {}

        for fmt in request.config.output_formats:
            generator = self._generators.get(fmt)
            if generator is None:
                logger.warning(f"No generator for format: {fmt}")
                continue

            try:
                content = generator.generate(request.match_results, request.updates)
                reports[fmt] = content
                logger.debug(f"Generated {fmt} report ({len(content)} bytes)")
            except Exception as e:
                logger.error(f"Failed to generate {fmt} report: {e}")

        return GenerateReportsResponse(reports=reports)