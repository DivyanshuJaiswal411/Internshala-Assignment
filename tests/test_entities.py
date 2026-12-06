"""
Tests for Domain Entities.
Following TDD: test behavior, not implementation.
"""
from __future__ import annotations
import pytest
from datetime import datetime

from src.domain import (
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
    DataValidationError,
    UnitMismatchError,
)


class TestValueObjects:
    """Tests for immutable value objects."""

    def test_product_id_valid(self):
        pid = ProductId("ABC123")
        assert pid.value == "ABC123"

    def test_product_id_empty_raises(self):
        with pytest.raises(ValueError, match="cannot be empty"):
            ProductId("")

    def test_price_negative_raises(self):
        with pytest.raises(ValueError, match="cannot be negative"):
            Price(-10)

    def test_price_addition(self):
        p1 = Price(100)
        p2 = Price(50)
        assert (p1 + p2).amount == 150

    def test_quantity_with_unit(self):
        qty = Quantity(5.5, "kg")
        assert qty.value == 5.5
        assert qty.unit == "kg"

    def test_quantity_negative_raises(self):
        with pytest.raises(ValueError, match="cannot be negative"):
            Quantity(-1, "kg")

    def test_product_name_normalization(self):
        name = ProductName("  Desi Cow Fresh A2 Milk  ")
        assert name.raw == "  Desi Cow Fresh A2 Milk  "
        assert name.normalized == "desi cow fresh a2 milk"

    def test_product_name_removes_special_chars(self):
        name = ProductName("A2 Milk (Desi) - Natural!")
        # ProductName.normalize only lowercases, removes special chars, collapses spaces
        # Stop word removal happens in MatchingEngine's NormalizedName
        assert name.normalized == "a2 milk desi natural "
        assert "a2" in name.normalized
        assert "milk" in name.normalized
        assert "desi" in name.normalized
        assert "natural" in name.normalized


class TestCatalogueProduct:
    """Tests for CatalogueProduct entity."""

    def create_sample_product(self) -> CatalogueProduct:
        return CatalogueProduct(
            item_code=ItemCode("TEST001"),
            parent_product_name=ProductName("Test Product"),
            child_product_name=ProductName("500g"),
            price=Price(100),
            mrp=Price(120),
            stock=1000,
            quantity=Quantity(500, "g"),
            product_type="child_product",
            category="Test Category",
            sub_category="Test Sub",
            brand="Test Brand",
            status=ProductStatus.ENABLED,
        )

    def test_update_price_overwrites(self):
        product = self.create_sample_product()
        farmer = FarmerProduct(
            product_name=ProductName("Test Product 500g"),
            category="Test Category",
            ordered_qty=Quantity(10, "g"),
            delivered_qty=Quantity(5, "g"),
            unit="g",
            cost_price=Price(80),
            pack_size=1.0,
            pack_count=5,
            sale_price=Price(90),  # New price
            mrp=Price(120),
        )

        update = product.update_from_farmer(
            sale_price=farmer.sale_price,
            mrp=farmer.mrp,
            delivered_qty=farmer.delivered_qty
        )

        assert product.price.amount == 90
        assert 'price' in update.changes
        assert update.changes['price'][0].amount == 100  # old
        assert update.changes['price'][1].amount == 90   # new

    def test_update_mrp_overwrites(self):
        product = self.create_sample_product()
        farmer = FarmerProduct(
            product_name=ProductName("Test Product 500g"),
            category="Test Category",
            ordered_qty=Quantity(10, "g"),
            delivered_qty=Quantity(5, "g"),
            unit="g",
            cost_price=Price(80),
            pack_size=1.0,
            pack_count=5,
            sale_price=Price(100),
            mrp=Price(110),  # New MRP
        )

        update = product.update_from_farmer(
            sale_price=farmer.sale_price,
            mrp=farmer.mrp,
            delivered_qty=farmer.delivered_qty
        )

        assert product.mrp.amount == 110
        assert 'mrp' in update.changes

    def test_update_stock_adds_delivered(self):
        product = self.create_sample_product()
        farmer = FarmerProduct(
            product_name=ProductName("Test Product 500g"),
            category="Test Category",
            ordered_qty=Quantity(10, "kg"),
            delivered_qty=Quantity(200, "g"),  # 200g delivered
            unit="g",
            cost_price=Price(80),
            pack_size=1.0,
            pack_count=5,
            sale_price=Price(100),
            mrp=Price(120),
        )

        update = product.update_from_farmer(
            sale_price=farmer.sale_price,
            mrp=farmer.mrp,
            delivered_qty=farmer.delivered_qty
        )

        assert product.stock == 1200  # 1000 + 200
        assert 'stock' in update.changes
        assert update.changes['stock'] == (1000, 1200)

    def test_unit_conversion_kg_to_g(self):
        """kg delivered quantity should be converted to g for catalogue in g."""
        product = self.create_sample_product()  # unit = "g"
        farmer = FarmerProduct(
            product_name=ProductName("Test Product 500g"),
            category="Test Category",
            ordered_qty=Quantity(10, "kg"),
            delivered_qty=Quantity(5, "kg"),  # 5 kg = 5000 g
            unit="kg",
            cost_price=Price(80),
            pack_size=1.0,
            pack_count=5,
            sale_price=Price(100),
            mrp=Price(120),
        )

        update = product.update_from_farmer(
            sale_price=farmer.sale_price,
            mrp=farmer.mrp,
            delivered_qty=farmer.delivered_qty
        )

        # 5 kg = 5000 g, stock should increase by 5000
        assert product.stock == 6000  # 1000 + 5000
        assert 'stock' in update.changes
        assert update.changes['stock'] == (1000, 6000)

    def test_incompatible_units_raises(self):
        """Incompatible units (mass vs volume) should raise error."""
        product = self.create_sample_product()  # unit = "g" (mass)
        farmer = FarmerProduct(
            product_name=ProductName("Test Product 500g"),
            category="Test Category",
            ordered_qty=Quantity(10, "ml"),
            delivered_qty=Quantity(5, "ml"),  # Volume unit!
            unit="ml",
            cost_price=Price(80),
            pack_size=1.0,
            pack_count=5,
            sale_price=Price(100),
            mrp=Price(120),
        )

        with pytest.raises(ValueError, match="Unit mismatch"):
            product.update_from_farmer(
                sale_price=farmer.sale_price,
                mrp=farmer.mrp,
                delivered_qty=farmer.delivered_qty
            )

    def test_no_change_when_same_values(self):
        product = self.create_sample_product()
        farmer = FarmerProduct(
            product_name=ProductName("Test Product 500g"),
            category="Test Category",
            ordered_qty=Quantity(10, "kg"),
            delivered_qty=Quantity(0, "g"),
            unit="g",
            cost_price=Price(80),
            pack_size=1.0,
            pack_count=5,
            sale_price=Price(100),  # Same as current
            mrp=Price(120),         # Same as current
        )

        update = product.update_from_farmer(
            sale_price=farmer.sale_price,
            mrp=farmer.mrp,
            delivered_qty=farmer.delivered_qty
        )

        assert product.price.amount == 100
        assert product.mrp.amount == 120
        assert product.stock == 1000
        assert len(update.changes) == 0

    def test_has_changes_detects_modifications(self):
        product = self.create_sample_product()
        assert not product.has_changes()

        product.price = Price(90)
        assert product.has_changes()

    def test_get_audit_diff(self):
        product = self.create_sample_product()
        product.price = Price(90)
        product.mrp = Price(110)
        product.stock = 1200

        diff = product.get_audit_diff()
        assert "price" in diff
        assert "100 → 90" in diff["price"]
        assert "mrp" in diff
        assert "120 → 110" in diff["mrp"]
        assert "stock" in diff
        assert "1000 → 1200 (+200)" in diff["stock"]


class TestFarmerProduct:
    """Tests for FarmerProduct entity."""

    def test_matching_key(self):
        farmer = FarmerProduct(
            product_name=ProductName("Palak"),
            category="Leafy Vegetables",
            ordered_qty=Quantity(50, "Bundle"),
            delivered_qty=Quantity(45, "Bundle"),
            unit="Bundle",
            cost_price=Price(25),
            pack_size=1.0,
            pack_count=45,
            sale_price=Price(29),
            mrp=Price(30),
        )

        key = farmer.matching_key
        assert "palak" in key
        assert "leafy" in key
        assert "vegetables" in key


class TestMatchResult:
    """Tests for MatchResult value object."""

    def test_is_actionable_matched(self):
        from src.domain import MatchCandidate
        candidate = MatchCandidate(
            product=CatalogueProduct(
                item_code=ItemCode("TEST"),
                parent_product_name=ProductName("Test"),
                child_product_name=ProductName(""),
                price=Price(100),
                mrp=Price(120),
                stock=100,
                quantity=Quantity(1, "kg"),
                product_type="",
                category="",
                sub_category="",
                brand="",
                status=ProductStatus.ENABLED,
            ),
            jaccard_score=0.8,
            sequence_score=0.8,
            substring_match=True,
            category_bonus=0.1,
            combined_score=0.85
        )

        result = MatchResult(
            farmer_product=FarmerProduct(
                product_name=ProductName("Test"),
                category="",
                ordered_qty=Quantity(1, "kg"),
                delivered_qty=Quantity(1, "kg"),
                unit="kg",
                cost_price=Price(1),
                pack_size=1,
                pack_count=1,
                sale_price=Price(100),
                mrp=Price(120),
            ),
            status=MatchStatus.MATCHED,
            best_match=candidate
        )

        assert result.is_actionable is True

    def test_requires_review_ambiguous(self):
        result = MatchResult(
            farmer_product=FarmerProduct(
                product_name=ProductName("Test"),
                category="",
                ordered_qty=Quantity(1, "kg"),
                delivered_qty=Quantity(1, "kg"),
                unit="kg",
                cost_price=Price(1),
                pack_size=1,
                pack_count=1,
                sale_price=Price(100),
                mrp=Price(120),
            ),
            status=MatchStatus.AMBIGUOUS,
        )

        assert result.requires_review is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])