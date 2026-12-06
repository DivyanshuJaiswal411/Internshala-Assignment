"""
Adapter: Matching Engine Implementation.
Implements MatchingEngine port with advanced fuzzy matching algorithms.
"""
from __future__ import annotations
from typing import Sequence, List, Optional
from dataclasses import dataclass
import logging
import re
from difflib import SequenceMatcher
from rapidfuzz import fuzz, process

from src.domain import (
    MatchingEngine,
    FarmerProduct,
    CatalogueProduct,
    MatchResult,
    MatchCandidate,
    MatchStatus,
    AppConfig,
    MatchingError,
)

logger = logging.getLogger(__name__)

# Stop words for normalization (domain-specific)
STOP_WORDS = frozenset({
    'natural', 'organic', 'fresh', 'desi', 'native', 'traditional', 'traditionally',
    'handmade', 'homemade', 'certified', 'zero', 'residue', 'discounted', 'refund',
    'glass', 'jar', 'return', 'rs', 'rs.', 'inr', 'from', 'with', 'and', 'or', 'the',
    'a', 'an', 'of', 'for', 'on', 'in', 'to', 'by', 'kg', 'gm', 'g', 'ml', 'ltr',
    'liter', 'litre', 'piece', 'pc', 'pcs', 'pack', 'bundle', 'kg.', 'gm.', 'ml.',
    'ltr.', 'liter.', 'litre.', 'pc.', 'pcs.', 'pack.', 'bundle.', 'half', 'full',
    'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten',
    'half', 'quarter', 'kilo', 'gram', 'liter', 'milli', 'centi', 'deci'
})


@dataclass(frozen=True)
class NormalizedName:
    """Cached normalized name with tokens."""
    raw: str
    normalized: str
    tokens: frozenset[str]
    bigrams: frozenset[str]

    @classmethod
    def from_string(cls, raw: str) -> NormalizedName:
        normalized = cls._normalize(raw)
        tokens = frozenset(normalized.split()) if normalized else frozenset()
        bigrams = cls._generate_bigrams(normalized)
        return cls(raw=raw, normalized=normalized, tokens=tokens, bigrams=bigrams)

    @staticmethod
    def _normalize(name: str) -> str:
        if not name:
            return ""
        normalized = name.lower().strip()
        normalized = re.sub(r'[^\w\s]', ' ', normalized)
        normalized = re.sub(r'\s+', ' ', normalized)
        words = [w for w in normalized.split() if w not in STOP_WORDS and len(w) > 1]
        return ' '.join(words)

    @staticmethod
    def _generate_bigrams(text: str) -> frozenset[str]:
        """Generate character bigrams for fuzzy matching."""
        if len(text) < 2:
            return frozenset()
        return frozenset(text[i:i+2] for i in range(len(text)-1))


class MatchingEngineImpl:
    """
    Production-grade matching engine with multiple algorithms.

    Algorithms used:
    1. Token Jaccard Similarity (word overlap)
    2. Character Bigram Jaccard (handles typos)
    3. RapidFuzz WRatio (weighted combination)
    4. SequenceMatcher (subsequence matching)
    5. Substring containment
    6. Category alignment bonus
    """

    def __init__(self, config: AppConfig):
        self._config = config
        self._catalogue_cache: dict[str, NormalizedName] = {}
        self._farmer_cache: dict[str, NormalizedName] = {}

    def match(
        self,
        farmer_products: Sequence[FarmerProduct],
        catalogue_products: Sequence[CatalogueProduct]
    ) -> Sequence[MatchResult]:
        """Match all farmer products to catalogue."""
        logger.info(f"Starting matching: {len(farmer_products)} farmer × {len(catalogue_products)} catalogue")

        # Pre-compute normalized names for catalogue
        catalogue_index = self._build_catalogue_index(catalogue_products)

        results = []
        for farmer in farmer_products:
            try:
                result = self._match_single(farmer, catalogue_index)
                results.append(result)
            except Exception as e:
                logger.error(f"Error matching {farmer.product_name.raw}: {e}")
                results.append(MatchResult(
                    farmer_product=farmer,
                    status=MatchStatus.ERROR,
                    error=str(e)
                ))

        return results

    def _build_catalogue_index(self, products: Sequence[CatalogueProduct]) -> List[dict]:
        """Build searchable index of catalogue products."""
        index = []
        for product in products:
            # Combine parent + child for matching
            full_name = f"{product.parent_product_name.raw} {product.child_product_name.raw}".strip()
            norm = NormalizedName.from_string(full_name)

            index.append({
                'product': product,
                'full_name': full_name,
                'normalized': norm,
                'parent_norm': NormalizedName.from_string(product.parent_product_name.raw),
                'child_norm': NormalizedName.from_string(product.child_product_name.raw),
                'category_norm': NormalizedName.from_string(product.category),
                'sub_category_norm': NormalizedName.from_string(product.sub_category),
            })
        return index

    def _match_single(
        self,
        farmer: FarmerProduct,
        catalogue_index: List[dict]
    ) -> MatchResult:
        """Match a single farmer product against catalogue index."""
        farmer_norm = NormalizedName.from_string(farmer.product_name.raw)
        farmer_category_norm = NormalizedName.from_string(farmer.category)

        # Score all catalogue products
        scored = []
        for entry in catalogue_index:
            scores = self._compute_scores(farmer_norm, farmer_category_norm, entry)
            if scores.combined > 0:
                scored.append((scores, entry))

        if not scored:
            return MatchResult(
                farmer_product=farmer,
                status=MatchStatus.UNMATCHED
            )

        # Sort by combined score descending
        scored.sort(key=lambda x: x[0].combined, reverse=True)

        best_scores, best_entry = scored[0]
        second_best_scores = scored[1][0] if len(scored) > 1 else None

        # Determine match status
        status = self._determine_status(best_scores, second_best_scores)

        # Build candidates
        candidates = []
        for scores, entry in scored[:5]:  # Top 5 for ambiguous review
            candidates.append(MatchCandidate(
                product=entry['product'],
                jaccard_score=scores.jaccard,
                sequence_score=scores.sequence,
                substring_match=scores.substring,
                category_bonus=scores.category_bonus,
                combined_score=scores.combined
            ))

        return MatchResult(
            farmer_product=farmer,
            status=status,
            best_match=candidates[0] if candidates else None,
            alternatives=tuple(candidates[1:]) if len(candidates) > 1 else tuple()
        )

    @dataclass(frozen=True)
    class ScoreBreakdown:
        jaccard: float
        bigram_jaccard: float
        rapidfuzz: float
        sequence: float
        substring: bool
        category_bonus: float
        combined: float

    def _compute_scores(
        self,
        farmer_norm: NormalizedName,
        farmer_category_norm: NormalizedName,
        entry: dict
    ) -> ScoreBreakdown:
        """Compute all similarity scores."""
        cat_norm = entry['normalized']

        # 1. Token Jaccard (word-level)
        jaccard = self._jaccard(farmer_norm.tokens, cat_norm.tokens)

        # 2. Character Bigram Jaccard (handles typos/partial words)
        bigram_jaccard = self._jaccard(farmer_norm.bigrams, cat_norm.bigrams)

        # 3. RapidFuzz WRatio (state-of-the-art fuzzy matching)
        rapidfuzz = fuzz.WRatio(farmer_norm.normalized, cat_norm.normalized) / 100.0

        # 4. SequenceMatcher (subsequence)
        sequence = SequenceMatcher(None, farmer_norm.normalized, cat_norm.normalized).ratio()

        # 5. Substring match
        substring = (
            farmer_norm.normalized in cat_norm.normalized or
            cat_norm.normalized in farmer_norm.normalized
        )

        # 6. Category bonus
        category_bonus = 0.0
        if farmer_category_norm.normalized:
            cat_cat = entry['category_norm']
            cat_sub = entry['sub_category_norm']
            if (farmer_category_norm.normalized in cat_cat.normalized or
                cat_cat.normalized in farmer_category_norm.normalized):
                category_bonus = 0.1
            elif (farmer_category_norm.normalized in cat_sub.normalized or
                  cat_sub.normalized in farmer_category_norm.normalized):
                category_bonus = 0.05

        # Combined score (weighted ensemble)
        combined = (
            jaccard * 0.20 +
            bigram_jaccard * 0.15 +
            rapidfuzz * 0.35 +
            sequence * 0.15 +
            (0.15 if substring else 0) +
            category_bonus
        )

        return self.ScoreBreakdown(
            jaccard=jaccard,
            bigram_jaccard=bigram_jaccard,
            rapidfuzz=rapidfuzz,
            sequence=sequence,
            substring=substring,
            category_bonus=category_bonus,
            combined=combined
        )

    def _determine_status(
        self,
        best: ScoreBreakdown,
        second: Optional[ScoreBreakdown]
    ) -> MatchStatus:
        """Determine match status based on scores."""
        threshold = self._config.matching_threshold
        margin = self._config.ambiguity_margin

        if best.combined < threshold:
            return MatchStatus.UNMATCHED

        if second and (best.combined - second.combined) < margin:
            return MatchStatus.AMBIGUOUS

        return MatchStatus.MATCHED

    @staticmethod
    def _jaccard(set1: frozenset, set2: frozenset) -> float:
        """Jaccard similarity between two sets."""
        if not set1 and not set2:
            return 1.0
        if not set1 or not set2:
            return 0.0
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        return intersection / union