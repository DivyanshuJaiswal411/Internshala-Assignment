#!/usr/bin/env python3
"""
Product Updater - Main Application Entry Point.

Composition root: wires dependencies, orchestrates use cases.
Following Clean Architecture: main knows about all layers.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import sys
import traceback
from typing import Optional

# Infrastructure
from src.infrastructure.logging import setup_logging, get_logger
from src.infrastructure.config import ConfigLoader, PathResolver, FileConfig

# Domain
from src.domain import AppConfig, CatalogueRepository, FarmerExtractReader, MatchingEngine, ReportGenerator

# Adapters
from src.adapters.excel_catalogue_repository import ExcelCatalogueRepository
from src.adapters.excel_farmer_reader import ExcelFarmerExtractReader
from src.adapters.matching_engine import MatchingEngineImpl
from src.adapters.report_generators import JsonReportGenerator, ExcelReportGenerator, HtmlReportGenerator

# Use Cases
from src.use_cases import (
    MatchProductsUseCase,
    MatchProductsRequest,
    UpdateProductsUseCase,
    UpdateProductsRequest,
    GenerateReportsUseCase,
    GenerateReportsRequest,
)

# Exceptions
from src.domain import ProductUpdaterError, ConfigurationError, FileProcessingError

logger = get_logger(__name__)


@dataclass(frozen=True)
class CliArgs:
    """Parsed command line arguments."""
    catalogue_path: Optional[str] = None
    farmer_path: Optional[str] = None
    output_dir: Optional[str] = None
    config_path: Optional[str] = None
    threshold: Optional[float] = None
    formats: Optional[str] = None
    verbose: bool = False
    dry_run: bool = False


class Application:
    """
    Main application class.
    Composes all dependencies and runs the workflow.
    """

    def __init__(self, args: CliArgs):
        self._args = args
        self._config: Optional[AppConfig] = None
        self._paths: Optional[FileConfig] = None

    def run(self) -> int:
        """Execute the full workflow. Returns exit code."""
        try:
            # 1. Load configuration
            self._load_config()

            # 2. Setup logging
            self._setup_logging()

            logger.info("=" * 60)
            logger.info("Product Updater v2.0 - Starting")
            logger.info("=" * 60)

            # 3. Resolve paths
            self._resolve_paths()

            # 4. Create dependencies (Composition Root)
            deps = self._create_dependencies()

            # 5. Execute workflow
            result = self._execute_workflow(deps)

            # 6. Save outputs
            if not self._args.dry_run:
                self._save_outputs(result, deps)

            logger.info("=" * 60)
            logger.info("Product Updater - Completed Successfully")
            logger.info("=" * 60)
            return 0

        except ProductUpdaterError as e:
            logger.error(f"Application error: {e}")
            if self._args.verbose:
                traceback.print_exc()
            return 1
        except Exception as e:
            logger.critical(f"Unexpected error: {e}")
            traceback.print_exc()
            return 2

    def _load_config(self) -> None:
        """Load configuration from file/env/CLI."""
        base_config = ConfigLoader.from_file_or_env(self._args.config_path)

        # Override from CLI
        self._config = AppConfig(
            matching_threshold=self._args.threshold or base_config.matching_threshold,
            ambiguity_margin=base_config.ambiguity_margin,
            output_formats=tuple(self._args.formats.split(",")) if self._args.formats else base_config.output_formats,
            backup_original=base_config.backup_original,
            validate_units=base_config.validate_units,
            log_level="DEBUG" if self._args.verbose else base_config.log_level,
        )
        logger.debug(f"Config: {self._config}")

    def _setup_logging(self) -> None:
        """Initialize logging."""
        setup_logging(
            level=self._config.log_level,
            log_file=self._paths.output_dir / "product_updater.log" if self._paths else None,
            json_format=False
        )

    def _resolve_paths(self) -> None:
        """Resolve all file paths."""
        resolver = PathResolver(".")

        catalogue_path = Path(self._args.catalogue_path) if self._args.catalogue_path else resolver.resolve_catalogue()
        farmer_path = Path(self._args.farmer_path) if self._args.farmer_path else resolver.resolve_farmer_extract()
        output_dir = Path(self._args.output_dir) if self._args.output_dir else resolver.resolve_output_dir()

        self._paths = FileConfig(
            catalogue_path=str(catalogue_path),
            farmer_extract_path=str(farmer_path),
            output_dir=str(output_dir),
            output_formats=self._config.output_formats,
        )
        logger.info(f"Paths: catalogue={catalogue_path}, farmer={farmer_path}, output={output_dir}")

    def _create_dependencies(self) -> dict:
        """Composition root: create all adapters and use cases."""
        # Repositories (adapters)
        catalogue_repo = ExcelCatalogueRepository(
            self._paths.catalogue_path,
            backup=self._config.backup_original
        )
        farmer_reader = ExcelFarmerExtractReader(self._paths.farmer_extract_path)

        # Matching engine
        matching_engine = MatchingEngineImpl(self._config)

        # Report generators
        generators: dict[str, ReportGenerator] = {}
        if "json" in self._config.output_formats:
            generators["json"] = JsonReportGenerator()
        if "xlsx" in self._config.output_formats:
            generators["xlsx"] = ExcelReportGenerator()
        if "html" in self._config.output_formats:
            generators["html"] = HtmlReportGenerator()

        # Use cases
        match_use_case = MatchProductsUseCase(matching_engine, self._config)
        update_use_case = UpdateProductsUseCase(self._config)
        report_use_case = GenerateReportsUseCase(generators)

        return {
            "catalogue_repo": catalogue_repo,
            "farmer_reader": farmer_reader,
            "match_use_case": match_use_case,
            "update_use_case": update_use_case,
            "report_use_case": report_use_case,
            "output_paths": self._resolve_output_paths(),
        }

    def _resolve_output_paths(self) -> dict[str, Path]:
        """Generate output file paths."""
        # Output directory is already resolved in _paths
        output_dir = Path(self._paths.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        base_name = "Product Details XL Updated"
        return {
            "catalogue_xlsx": output_dir / f"{base_name}.xlsx",
            "report_xlsx": output_dir / f"{base_name}_report.xlsx",
            "json": output_dir / f"{base_name}_report.json",
            "html": output_dir / f"{base_name}_report.html",
        }

    def _execute_workflow(self, deps: dict) -> dict:
        """Run the core workflow."""
        logger.info("Step 1/4: Loading data...")
        catalogue_products = deps["catalogue_repo"].load_all()
        farmer_products = deps["farmer_reader"].read()

        logger.info(f"Loaded {len(catalogue_products)} catalogue products, {len(farmer_products)} farmer products")

        logger.info("Step 2/4: Matching products...")
        match_request = MatchProductsRequest(
            farmer_products=farmer_products,
            catalogue_products=catalogue_products,
            config=self._config
        )
        match_response = deps["match_use_case"].execute(match_request)

        logger.info("Step 3/4: Applying updates...")
        update_request = UpdateProductsRequest(
            catalogue_products=catalogue_products,
            match_results=match_response.results,
            config=self._config
        )
        update_response = deps["update_use_case"].execute(update_request)

        logger.info("Step 4/4: Generating reports...")
        report_request = GenerateReportsRequest(
            match_results=match_response.results,
            updates=update_response.updates,
            config=self._config
        )
        report_response = deps["report_use_case"].execute(report_request)

        return {
            "catalogue_products": update_response.updated_products,
            "match_response": match_response,
            "update_response": update_response,
            "report_response": report_response,
        }

    def _save_outputs(self, result: dict, deps: dict) -> None:
        """Save updated catalogue and reports."""
        output_paths = deps["output_paths"]

        # Save updated catalogue
        if "xlsx" in self._config.output_formats:
            output_catalogue_path = output_paths['catalogue_xlsx']
            # Create a new repository for the output file
            output_catalogue_repo = ExcelCatalogueRepository(output_catalogue_path, backup=False)
            output_catalogue_repo.save_all(result["catalogue_products"])
            logger.info(f"Saved updated catalogue to {output_catalogue_path}")

        # Save reports
        for fmt, content in result["report_response"].reports.items():
            path_key = f"report_{fmt}" if fmt != "json" else "json"
            if fmt == "xlsx":
                path_key = "report_xlsx"
            path = output_paths.get(path_key)
            if path:
                path.write_bytes(content)
                logger.info(f"Saved {fmt} report to {path}")

        # Print summary
        match_resp = result["match_response"]
        update_resp = result["update_response"]
        logger.info(f"Summary: {match_resp.summary.matched} matched, "
                    f"{match_resp.summary.ambiguous} ambiguous, "
                    f"{match_resp.summary.unmatched} unmatched, "
                    f"{len(update_resp.updates)} updates applied")


def parse_args() -> CliArgs:
    """Parse command line arguments."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Product Updater - Update product catalogue from farmer extract",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m src.main                                    # Use defaults
  python -m src.main -c catalogue.xls -f farmer.xls    # Custom paths
  python -m src.main --threshold 0.7 --formats xlsx,json  # Custom matching
  python -m src.main --dry-run                          # Test without saving
  python -m src.main -v                                 # Verbose logging
        """
    )
    parser.add_argument("-c", "--catalogue", dest="catalogue_path",
                        help="Path to product catalogue Excel file")
    parser.add_argument("-f", "--farmer", dest="farmer_path",
                        help="Path to farmer extract Excel file")
    parser.add_argument("-o", "--output", dest="output_dir",
                        help="Output directory")
    parser.add_argument("--config", dest="config_path",
                        help="Path to JSON config file")
    parser.add_argument("--threshold", dest="threshold", type=float,
                        help="Matching threshold (0.0-1.0)")
    parser.add_argument("--formats", dest="formats",
                        help="Output formats (comma-separated): xlsx,json,html")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Enable debug logging")
    parser.add_argument("--dry-run", action="store_true",
                        help="Run without saving outputs")

    args = parser.parse_args()
    return CliArgs(
        catalogue_path=args.catalogue_path,
        farmer_path=args.farmer_path,
        output_dir=args.output_dir,
        config_path=args.config_path,
        threshold=args.threshold,
        formats=args.formats,
        verbose=args.verbose,
        dry_run=args.dry_run,
    )


def main() -> int:
    """Main entry point."""
    args = parse_args()
    app = Application(args)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())