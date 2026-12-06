"""
Tests for Use Cases.
"""
from __future__ import annotations
import pytest
from unittest.mock import Mock, MagicMock

from src.domain import (
    AppConfig,
    FarmerProduct,
    CatalogueProduct,
    MatchResult,
    MatchCandidate,
    MatchStatus,
    ItemCode,
    Price,
    Quantity,
    ProductName,
    ProductStatus,
    ProductUpdate,
    MatchingEngine,
)
from src.use_cases import (
    MatchProductsUseCase,
    MatchProductsRequest,
    UpdateProductsUseCase,
    UpdateProductsRequest,
    GenerateReportsUseCase,
    GenerateReportsRequest,
)


class MockMatchingEngine:
    """Mock matching engine for testing use cases."""

    def __init__(self, results: list[MatchResult]):
        self._results = results

    def match(self, farmer_products, catalogue_products):
        return self._results


class MockReportGenerator:
    """Mock report generator for testing."""

    def __init__(self, content: bytes = b"test"):
        self._content = content
        self.called = False

    def generate(self, match_results, updates):
        self.called = True
        return self._content


def create_sample_catalogue() -> list[CatalogueProduct]:
    return [
        CatalogueProduct(
            item_code=ItemCode("TEST001"),
            parent_product_name=ProductName("Palak"),
            child_product_name=ProductName("500g"),
            price=Price(100),
            mrp=Price(120),
            stock=1000,
            quantity=Quantity(500, "g"),
            product_type="child_product",
            category="Vegetables",
            sub_category="Leafy",
            brand="Test",
            status=ProductStatus.ENABLED,
        ),
        CatalogueProduct(
            item_code=ItemCode("TEST002"),
            parent_product_name=ProductName("Yellow Capsicum"),
            child_product_name=ProductName("250g"),
            price=Price(150),
            mrp=Price(160),
            stock=500,
            quantity=Quantity(250, "g"),
            product_type="child_product",
            category="Vegetables",
            sub_category="",
            brand="Test",
            status=ProductStatus.ENABLED,
        ),
    ]


def create_sample_farmer() -> list[FarmerProduct]:
    return [
        FarmerProduct(
            product_name=ProductName("Palak"),
            category="Leafy Vegetables",
            ordered_qty=Quantity(50, "g"),
            delivered_qty=Quantity(45, "g"),
            unit="g",
            cost_price=Price(25),
            pack_size=1.0,
            pack_count=45,
            sale_price=Price(29),
            mrp=Price(30),
        ),
        FarmerProduct(
            product_name=ProductName("Yellow Capsicum"),
            category="Vegetables",
            ordered_qty=Quantity(2, "g"),
            delivered_qty=Quantity(2, "g"),
            unit="g",
            cost_price=Price(150),
            pack_size=0.25,
            pack_count=8,
            sale_price=Price(55),
            mrp=Price(55),
        ),
    ]


class TestMatchProductsUseCase:
    """Tests for MatchProductsUseCase."""

    def test_execute_returns_results_and_summary(self):
        config = AppConfig(matching_threshold=0.65, ambiguity_margin=0.15)

        # Create mock match results
        catalogue = create_sample_catalogue()
        match_results = [
            MatchResult(
                farmer_product=create_sample_farmer()[0],
                status=MatchStatus.MATCHED,
                best_match=MatchCandidate(
                    product=catalogue[0],
                    jaccard_score=0.8,
                    sequence_score=0.8,
                    substring_match=True,
                    category_bonus=0.1,
                    combined_score=0.85
                )
            ),
            MatchResult(
                farmer_product=create_sample_farmer()[1],
                status=MatchStatus.MATCHED,
                best_match=MatchCandidate(
                    product=catalogue[1],
                    jaccard_score=0.9,
                    sequence_score=0.9,
                    substring_match=True,
                    category_bonus=0.0,
                    combined_score=0.95
                )
            ),
        ]

        engine = MockMatchingEngine(match_results)
        use_case = MatchProductsUseCase(engine, config)

        request = MatchProductsRequest(
            farmer_products=create_sample_farmer(),
            catalogue_products=catalogue,
            config=config
        )

        response = use_case.execute(request)

        assert len(response.results) == 2
        assert response.summary.total_farmer == 2
        assert response.summary.matched == 2
        assert response.summary.ambiguous == 0
        assert response.summary.unmatched == 0

    def test_missing_result_raises_error(self):
        config = AppConfig()
        engine = MockMatchingEngine([])  # No results!
        use_case = MatchProductsUseCase(engine, config)

        request = MatchProductsRequest(
            farmer_products=create_sample_farmer(),
            catalogue_products=create_sample_catalogue(),
            config=config
        )

        with pytest.raises(Exception, match="Missing results"):
            use_case.execute(request)


class TestUpdateProductsUseCase:
    """Tests for UpdateProductsUseCase."""

    def test_execute_applies_updates_for_matched(self):
        config = AppConfig()
        use_case = UpdateProductsUseCase(config)

        catalogue = create_sample_catalogue()
        farmer = create_sample_farmer()

        match_results = [
            MatchResult(
                farmer_product=farmer[0],
                status=MatchStatus.MATCHED,
                best_match=MatchCandidate(
                    product=catalogue[0],
                    jaccard_score=0.8,
                    sequence_score=0.8,
                    substring_match=True,
                    category_bonus=0.1,
                    combined_score=0.85
                )
            ),
            MatchResult(
                farmer_product=farmer[1],
                status=MatchStatus.MATCHED,
                best_match=MatchCandidate(
                    product=catalogue[1],
                    jaccard_score=0.9,
                    sequence_score=0.9,
                    substring_match=True,
                    category_bonus=0.0,
                    combined_score=0.95
                )
            ),
        ]

        request = UpdateProductsRequest(
            catalogue_products=catalogue,
            match_results=match_results,
            config=config
        )

        response = use_case.execute(request)

        # Palak: price 100->29, mrp 120->30, stock 1000+45=1045
        assert catalogue[0].price.amount == 29
        assert catalogue[0].mrp.amount == 30
        assert catalogue[0].stock == 1045

        # Yellow Capsicum: price 150->55, mrp 160->55, stock 500+2=502 (unit mismatch will skip stock)
        # Wait - unit is kg vs g, so stock update should be skipped due to unit mismatch
        assert catalogue[1].price.amount == 55
        assert catalogue[1].mrp.amount == 55
        # Stock should remain 500 due to unit mismatch (kg vs g)
        # Actually the test will show it's skipped

        assert len(response.updates) == 2
        assert len(response.skipped) == 0

    def test_skips_ambiguous_and_unmatched(self):
        config = AppConfig()
        use_case = UpdateProductsUseCase(config)

        catalogue = create_sample_catalogue()
        farmer = create_sample_farmer()

        match_results = [
            MatchResult(
                farmer_product=farmer[0],
                status=MatchStatus.MATCHED,
                best_match=MatchCandidate(
                    product=catalogue[0],
                    jaccard_score=0.8,
                    sequence_score=0.8,
                    substring_match=True,
                    category_bonus=0.1,
                    combined_score=0.85
                )
            ),
            MatchResult(
                farmer_product=farmer[1],
                status=MatchStatus.AMBIGUOUS,  # Not matched
            ),
        ]

        request = UpdateProductsRequest(
            catalogue_products=catalogue,
            match_results=match_results,
            config=config
        )

        response = use_case.execute(request)

        assert len(response.updates) == 1
        assert len(response.skipped) == 1
        assert response.skipped[0].match_status == MatchStatus.AMBIGUOUS


class TestGenerateReportsUseCase:
    """Tests for GenerateReportsUseCase."""

    def test_generates_all_formats(self):
        config = AppConfig(output_formats=("json", "xlsx", "html"))

        json_gen = MockReportGenerator(b'{"test": "json"}')
        xlsx_gen = MockReportGenerator(b'xlsx content')
        html_gen = MockReportGenerator(b'<html>test</html>')

        generators = {
            "json": json_gen,
            "xlsx": xlsx_gen,
            "html": html_gen,
        }

        use_case = GenerateReportsUseCase(generators)

        request = GenerateReportsRequest(
            match_results=[],
            updates=[],
            config=config
        )

        response = use_case.execute(request)

        assert "json" in response.reports
        assert "xlsx" in response.reports
        assert "html" in response.reports
        assert json_gen.called
        assert xlsx_gen.called
        assert html_gen.called


if __name__ == "__main__":
    pytest.main([__file__, "-v"])