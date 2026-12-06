"""
Domain Entities - Core business models with identity and behavior.
Following DDD tactical patterns: Entities have identity, Value Objects are immutable.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from enum import Enum
import uuid


class ProductStatus(Enum):
    """Product availability status."""
    ENABLED = "Enabled"
    DISABLED = "Disabled"
    OUT_OF_STOCK = "Out of Stock"


class MatchStatus(Enum):
    """Result of product matching."""
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"
    UNMATCHED = "unmatched"
    ERROR = "error"


@dataclass(frozen=True)
class ProductId:
    """Value Object: Unique product identifier."""
    value: str

    def __post_init__(self):
        if not self.value or not self.value.strip():
            raise ValueError("ProductId cannot be empty")


@dataclass(frozen=True)
class ItemCode:
    """Value Object: Inventory item code."""
    value: str

    def __post_init__(self):
        if not self.value or not self.value.strip():
            raise ValueError("ItemCode cannot be empty")


@dataclass(frozen=True)
class Price:
    """Value Object: Monetary amount with validation."""
    amount: float

    def __post_init__(self):
        if self.amount < 0:
            raise ValueError("Price cannot be negative")

    def __add__(self, other: Price) -> Price:
        if not isinstance(other, Price):
            return NotImplemented
        return Price(self.amount + other.amount)


@dataclass(frozen=True)
class Quantity:
    """Value Object: Stock quantity with unit."""
    value: float
    unit: str

    def __post_init__(self):
        if self.value < 0:
            raise ValueError("Quantity cannot be negative")
        if not self.unit or not self.unit.strip():
            raise ValueError("Unit cannot be empty")


@dataclass(frozen=True)
class ProductName:
    """Value Object: Normalized product name for matching."""
    raw: str
    normalized: str = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, 'normalized', self._normalize(self.raw))

    @staticmethod
    def _normalize(name: str) -> str:
        """Normalize for fuzzy matching."""
        import re
        if not name:
            return ""
        # Lowercase, remove special chars, collapse spaces
        normalized = name.lower().strip()
        normalized = re.sub(r'[^\w\s]', ' ', normalized)
        normalized = re.sub(r'\s+', ' ', normalized)
        return normalized


@dataclass
class CatalogueProduct:
    """
    Entity: Product in the master catalogue.
    Has identity (item_code) and mutable state (price, mrp, stock).
    """
    item_code: ItemCode
    parent_product_name: ProductName
    child_product_name: ProductName
    price: Price
    mrp: Price
    stock: int
    quantity: Quantity
    product_type: str
    category: str
    sub_category: str
    brand: str
    status: ProductStatus
    product_id: ProductId = field(default_factory=lambda: ProductId(str(uuid.uuid4())))
    _original_price: Optional[Price] = field(default=None, repr=False)
    _original_mrp: Optional[Price] = field(default=None, repr=False)
    _original_stock: Optional[int] = field(default=None, repr=False)

    def __post_init__(self):
        # Snapshot original values for audit trail
        self._original_price = Price(self.price.amount)
        self._original_mrp = Price(self.mrp.amount)
        self._original_stock = self.stock

    def update_from_farmer(
        self,
        sale_price: Optional[Price],
        mrp: Optional[Price],
        delivered_qty: Optional[Quantity]
    ) -> ProductUpdate:
        """
        Apply farmer extract updates. Returns audit record.
        Business rule: only overwrite price/mrp, add to stock.
        """
        changes = {}

        if sale_price is not None and sale_price != self.price:
            changes['price'] = (self.price, sale_price)
            self.price = sale_price

        if mrp is not None and mrp != self.mrp:
            changes['mrp'] = (self.mrp, mrp)
            self.mrp = mrp

        if delivered_qty is not None and delivered_qty.value > 0:
            # Normalize units for comparison and conversion
            cat_unit = self.quantity.unit.lower().strip()
            farmer_unit = delivered_qty.unit.lower().strip()
            
            # Unit conversion factors to base units by category
            # Base units: g (mass), ml (volume), pc (count)
            mass_units = {'g': 1, 'gm': 1, 'gram': 1, 'grams': 1, 'kg': 1000, 'kgs': 1000, 'kilogram': 1000, 'kilograms': 1000}
            volume_units = {'ml': 1, 'mls': 1, 'milliliter': 1, 'milliliters': 1, 'l': 1000, 'ltr': 1000, 'ltrs': 1000, 'liter': 1000, 'liters': 1000, 'litre': 1000, 'litres': 1000}
            count_units = {'pc': 1, 'pcs': 1, 'piece': 1, 'pieces': 1, 'bundle': 1, 'bundles': 1, 'pack': 1, 'packs': 1}
            
            # Determine unit categories
            def get_unit_category(unit: str) -> str | None:
                if unit in mass_units:
                    return 'mass'
                if unit in volume_units:
                    return 'volume'
                if unit in count_units:
                    return 'count'
                return None
            
            cat_category = get_unit_category(cat_unit)
            farmer_category = get_unit_category(farmer_unit)
            
            if cat_category is None or farmer_category is None:
                raise ValueError(
                    f"Unknown unit: catalogue='{self.quantity.unit}', farmer='{delivered_qty.unit}'"
                )
            
            # Units must be in same category (mass, volume, or count)
            if cat_category != farmer_category:
                raise ValueError(
                    f"Unit mismatch: catalogue={self.quantity.unit} ({cat_category}), "
                    f"farmer={delivered_qty.unit} ({farmer_category}) - incompatible categories"
                )
            
            # Get conversion factors from appropriate category
            unit_map = {'mass': mass_units, 'volume': volume_units, 'count': count_units}[cat_category]
            cat_factor = unit_map[cat_unit]
            farmer_factor = unit_map[farmer_unit]
            
            # Convert delivered quantity to catalogue base unit
            # delivered_qty.value is in farmer_unit, we need it in catalogue's base unit
            # So: value_in_base = value * farmer_factor / cat_factor
            converted_value = delivered_qty.value * farmer_factor / cat_factor
            
            changes['stock'] = (self.stock, self.stock + int(converted_value))
            self.stock += int(converted_value)

        return ProductUpdate(
            item_code=self.item_code,
            changes=changes,
            timestamp=datetime.now()
        )

    def has_changes(self) -> bool:
        return (
            self.price != self._original_price or
            self.mrp != self._original_mrp or
            self.stock != self._original_stock
        )

    def get_audit_diff(self) -> dict:
        """Get human-readable diff for reporting."""
        diff = {}
        if self.price != self._original_price:
            diff['price'] = f"{self._original_price.amount} → {self.price.amount}"
        if self.mrp != self._original_mrp:
            diff['mrp'] = f"{self._original_mrp.amount} → {self.mrp.amount}"
        if self.stock != self._original_stock:
            diff['stock'] = f"{self._original_stock} → {self.stock} (+{self.stock - self._original_stock})"
        return diff


@dataclass(frozen=True)
class FarmerProduct:
    """
    Entity: Product from farmer extract (immutable input).
    """
    product_name: ProductName
    category: str
    ordered_qty: Quantity
    delivered_qty: Quantity
    unit: str
    cost_price: Price
    pack_size: float
    pack_count: int
    sale_price: Price
    mrp: Price

    @property
    def matching_key(self) -> str:
        """Key used for matching: name + category."""
        return f"{self.product_name.normalized}|{self.category.lower().strip()}"


@dataclass(frozen=True)
class ProductUpdate:
    """Value Object: Audit record of a product update."""
    item_code: ItemCode
    changes: dict
    timestamp: datetime


@dataclass(frozen=True)
class MatchCandidate:
    """Value Object: A potential catalogue match with scores."""
    product: CatalogueProduct
    jaccard_score: float
    sequence_score: float
    substring_match: bool
    category_bonus: float
    combined_score: float

    @property
    def is_strong_match(self) -> bool:
        return self.combined_score >= 0.7

    @property
    def match_quality(self) -> str:
        if self.combined_score >= 0.85:
            return "excellent"
        elif self.combined_score >= 0.7:
            return "good"
        elif self.combined_score >= 0.55:
            return "fair"
        return "poor"


@dataclass(frozen=True)
class MatchResult:
    """Value Object: Complete match result with status and candidates."""
    farmer_product: FarmerProduct
    status: MatchStatus
    best_match: Optional[MatchCandidate] = None
    alternatives: tuple = field(default_factory=tuple)
    error: Optional[str] = None

    @property
    def is_actionable(self) -> bool:
        return self.status == MatchStatus.MATCHED and self.best_match is not None

    @property
    def requires_review(self) -> bool:
        return self.status == MatchStatus.AMBIGUOUS