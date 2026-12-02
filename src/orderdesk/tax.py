"""Region/category tax rates with hierarchical fallback.

Regions are hierarchical, separated by ``-`` (``"US-CA-SF"`` → ``"US-CA"`` →
``"US"``). For a given region and category, lookup tries in order:

1. ``(region, category)``
2. ``(region, "*")``
3. the parent region, repeating steps 1–2
4. ``("*", category)`` then ``("*", "*")``

and raises :class:`TaxRuleNotFoundError` if nothing matches.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, Iterator, List, Tuple

from .errors import TaxRuleNotFoundError
from .money import Money, Number, to_decimal

WILDCARD = "*"


def normalize_region(region: str) -> str:
    normalized = region.strip().upper()
    if not normalized:
        raise ValueError("region must not be empty")
    return normalized


def _normalize_category(category: str) -> str:
    normalized = category.strip().lower()
    if not normalized:
        raise ValueError("category must not be empty")
    return normalized


def region_chain(region: str) -> List[str]:
    """``"US-CA-SF"`` → ``["US-CA-SF", "US-CA", "US"]``."""
    region = normalize_region(region)
    if region == WILDCARD:
        return []
    parts = region.split("-")
    return ["-".join(parts[:i]) for i in range(len(parts), 0, -1)]


class TaxTable:
    def __init__(self, rounding: str = ROUND_HALF_UP) -> None:
        self._rates: Dict[Tuple[str, str], Decimal] = {}
        self.rounding = rounding

    def set_rate(self, region: str, category: str, rate: Number) -> None:
        value = to_decimal(rate)
        if value < 0 or value >= 1:
            raise ValueError("rate must be in [0, 1)")
        self._rates[(normalize_region(region), _normalize_category(category))] = value

    def rate_for(self, region: str, category: str) -> Decimal:
        cat = _normalize_category(category)
        for reg in region_chain(region) + [WILDCARD]:
            for c in (cat, WILDCARD):
                rate = self._rates.get((reg, c))
                if rate is not None:
                    return rate
        raise TaxRuleNotFoundError(normalize_region(region), cat)

    def tax_for(self, amount: Money, region: str, category: str) -> Money:
        return amount.multiply(self.rate_for(region, category), rounding=self.rounding)

    def __iter__(self) -> Iterator[Tuple[str, str, Decimal]]:
        for (region, category), rate in sorted(self._rates.items()):
            yield region, category, rate

    def __len__(self) -> int:
        return len(self._rates)
