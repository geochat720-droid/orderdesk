"""Product catalog."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, Iterator, List, Optional

from .errors import CurrencyMismatchError, DuplicateProductError, ProductNotFoundError
from .money import Money


def normalize_sku(sku: str) -> str:
    """SKUs are case-insensitive and surrounding whitespace is ignored."""
    if not isinstance(sku, str):
        raise TypeError("sku must be a string")
    normalized = sku.strip().upper()
    if not normalized:
        raise ValueError("sku must not be empty")
    if any(ch.isspace() for ch in normalized):
        raise ValueError(f"sku must not contain whitespace: {sku!r}")
    return normalized


def normalize_tag(tag: str) -> str:
    normalized = tag.strip().lower()
    if not normalized:
        raise ValueError("tag must not be empty")
    return normalized


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price: Money
    tax_category: str = "standard"
    tags: FrozenSet[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        object.__setattr__(self, "sku", normalize_sku(self.sku))
        name = self.name.strip()
        if not name:
            raise ValueError("product name must not be empty")
        object.__setattr__(self, "name", name)
        if not isinstance(self.price, Money):
            raise TypeError("price must be Money")
        if self.price.is_negative():
            raise ValueError("price must not be negative")
        category = self.tax_category.strip().lower()
        if not category:
            raise ValueError("tax_category must not be empty")
        object.__setattr__(self, "tax_category", category)
        object.__setattr__(self, "tags", frozenset(normalize_tag(t) for t in self.tags))

    def has_tag(self, tag: str) -> bool:
        return normalize_tag(tag) in self.tags


class Catalog:
    """A collection of products sharing a single currency."""

    def __init__(self, currency: str, products: Optional[Iterable[Product]] = None) -> None:
        self.currency = Money.zero(currency).currency
        self._products: Dict[str, Product] = {}
        for product in products or ():
            self.add(product)

    def add(self, product: Product) -> None:
        if product.price.currency != self.currency:
            raise CurrencyMismatchError(self.currency, product.price.currency)
        if product.sku in self._products:
            raise DuplicateProductError(product.sku)
        self._products[product.sku] = product

    def replace(self, product: Product) -> None:
        """Replace an existing product with the same SKU."""
        if product.price.currency != self.currency:
            raise CurrencyMismatchError(self.currency, product.price.currency)
        if product.sku not in self._products:
            raise ProductNotFoundError(product.sku)
        self._products[product.sku] = product

    def remove(self, sku: str) -> Product:
        key = normalize_sku(sku)
        try:
            return self._products.pop(key)
        except KeyError:
            raise ProductNotFoundError(key) from None

    def get(self, sku: str) -> Product:
        key = normalize_sku(sku)
        try:
            return self._products[key]
        except KeyError:
            raise ProductNotFoundError(key) from None

    def by_tag(self, tag: str) -> List[Product]:
        wanted = normalize_tag(tag)
        return [p for p in self if wanted in p.tags]

    def __contains__(self, sku: object) -> bool:
        if not isinstance(sku, str):
            return False
        try:
            return normalize_sku(sku) in self._products
        except ValueError:
            return False

    def __iter__(self) -> Iterator[Product]:
        return iter(sorted(self._products.values(), key=lambda p: p.sku))

    def __len__(self) -> int:
        return len(self._products)
