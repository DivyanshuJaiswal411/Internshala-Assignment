"""
Tests for Matching Engine.
"""
from __future__ import annotations
import pytest

from src.domain import (
    AppConfig,
    FarmerProduct,
    CatalogueProduct,
    ItemCode,
    Price,
    Quantity,
    ProductName,
    ProductStatus,
)
from src.adapters.matching_engine import MatchingEngineImpl, NormalizedName


class TestNormalizedName:
    """Tests for name normalization."""

    def test_basic_normalization(self):
        norm = NormalizedName.from_string("  Palak  ")
        assert norm.normalized == "palak"
        assert norm.tokens == frozenset({"palak"})

    def test_removes_stop_words(self):
        norm = NormalizedName.from_string("Fresh Natural Palak")
        assert "fresh" not in norm.tokens
        assert "natural" not in norm.tokens
        assert "palak" in norm.tokens

    def test_removes_special_chars(self):
        norm = NormalizedName.from_string("A2 Milk (Desi) - Natural!")
        assert norm.normalized == "a2 milk"
        assert "desi" not in norm.tokens
        assert "natural" not in norm.tokens

    def test_bigrams_generated(self):
        norm = NormalizedName.from_string("palak")
        assert "pa" in norm.bigrams
        assert "al" in norm.bigrams
        assert "la" in norm.bigrams
        assert "ak" in norm.bigrams


class TestMatchingEngine:
    """Tests for MatchingEngineImpl."""

    def create_config(self) -> AppConfig:
        return AppConfig(
            matching_threshold=0.65,
            ambiguity_margin=0.15,
            output_formats=("json",),
        )

    def create_catalogue_product(
        self,
        parent: str,
        child: str = "",
        item_code: str = "TEST001",
        category: str = "Vegetables"
    ) -> CatalogueProduct:
        return CatalogueProduct(
            item_code=ItemCode(item_code),
            parent_product_name=ProductName(parent),
            child_product_name=ProductName(child),
            price=Price(100),
            mrp=Price(120),
            stock=1000,
            quantity=Quantity(500, "g"),
            product_type="child_product",
            category=category,
            sub_category="",
            brand="Test",
            status=ProductStatus.ENABLED,
        )

    def create_farmer_product(
        self,
        name: str,
        category: str = "Vegetables",
        sale_price: float = 100,
        mrp: float = 120
    ) -> FarmerProduct:
        return FarmerProduct(
            product_name=ProductName(name),
            category=category,
            ordered_qty=Quantity(10, "g"),
            delivered_qty=Quantity(5, "g"),
            unit="g",
            cost_price=Price(80),
            pack_size=1.0,
            pack_count=5,
            sale_price=Price(sale_price),
            mrp=Price(mrp),
        )

    def test_exact_match(self):
        """Exact name match should score 1.0."""
        config = self.create_config()
        engine = MatchingEngineImpl(config)

        catalogue = [self.create_catalogue_product("Palak", "500g")]
        farmer = [self.create_farmer_product("Palak 500g")]

        results = engine.match(farmer, catalogue)

        assert len(results) == 1
        assert results[0].status.value == "matched"
        assert results[0].best_match is not None
        assert results[0].best_match.combined_score > 0.9

    def test_fuzzy_match_typo(self):
        """Should handle minor typos."""
        config = self.create_config()
        engine = MatchingEngineImpl(config)

        catalogue = [self.create_catalogue_product("Yellow Capsicum", "250g")]
        farmer = [self.create_farmer_product("Yellow Capsicum")]  # Missing "250g"

        results = engine.match(farmer, catalogue)

        assert len(results) == 1
        assert results[0].status.value == "matched"
        assert results[0].best_match.combined_score > 0.7

    def test_category_bonus_applied(self):
        """Category match should boost score (verified by score difference)."""
        config = self.create_config()
        engine = MatchingEngineImpl(config)

        # Similar names, different categories - category bonus should apply
        catalogue = [
            self.create_catalogue_product("Palak Spinach", category="Leafy Vegetables"),
            self.create_catalogue_product("Palak Juice", category="Fresh Juices"),
        ]
        farmer = [self.create_farmer_product("Palak", category="Leafy Vegetables")]

        results = engine.match(farmer, catalogue)

        assert len(results) == 1
        # Category bonus is applied but not enough to overcome ambiguity margin
        # This is CORRECT behavior - similar names should be reviewed
        assert results[0].status.value == "ambiguous"

        # Verify category bonus was applied: the matching category should score higher
        best = results[0].best_match
        alt = results[0].alternatives[0]
        assert best.product.category == "Leafy Vegetables"
        assert best.combined_score > alt.combined_score  # Category bonus makes it higher

    def test_ambiguous_detection(self):
        """Two very similar products should be flagged ambiguous."""
        config = self.create_config()
        engine = MatchingEngineImpl(config)

        # Two pack sizes of same product
        catalogue = [
            self.create_catalogue_product("Rose Apple", "500g", item_code="ROSE001"),
            self.create_catalogue_product("Rose Apple", "1kg", item_code="ROSE002"),
        ]
        farmer = [self.create_farmer_product("Rose Apple")]  # No pack size specified

        results = engine.match(farmer, catalogue)

        assert len(results) == 1
        # Should be ambiguous because both have same name
        assert results[0].status.value == "ambiguous"
        assert len(results[0].alternatives) >= 1

    def test_unmatched_below_threshold(self):
        """Completely different product should be unmatched."""
        config = self.create_config()
        engine = MatchingEngineImpl(config)

        catalogue = [self.create_catalogue_product("Apple", "1kg")]
        farmer = [self.create_farmer_product("Banana")]

        results = engine.match(farmer, catalogue)

        assert len(results) == 1
        assert results[0].status.value == "unmatched"

    def test_substring_match(self):
        """Substring containment should boost score."""
        config = self.create_config()
        engine = MatchingEngineImpl(config)

        catalogue = [self.create_catalogue_product("Raw Banana (For Curry)", "1pc")]
        farmer = [self.create_farmer_product("Raw Banana")]

        results = engine.match(farmer, catalogue)

        assert len(results) == 1
        assert results[0].status.value == "matched"
        assert results[0].best_match.substring_match is True


class TestScoreBreakdown:
    """Tests for individual score components."""

    def test_jaccard_similarity(self):
        from src.adapters.matching_engine import MatchingEngineImpl
        engine = MatchingEngineImpl(AppConfig())

        # Identical sets
        assert engine._jaccard(frozenset({"a", "b"}), frozenset({"a", "b"})) == 1.0
        # No overlap
        assert engine._jaccard(frozenset({"a"}), frozenset({"b"})) == 0.0
        # Partial overlap
        assert engine._jaccard(frozenset({"a", "b"}), frozenset({"b", "c"})) == 1/3


if __name__ == "__main__":
    pytest.main([__file__, "-v"])