"""The pricing engine: gross → discounts → net → tax → total."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence, Tuple

from .catalog import Product
from .discounts import Discount
from .errors import CurrencyMismatchError
from .lines import PricedLine
from .money import Money
from .tax import TaxTable


@dataclass(frozen=True)
class LineTotal:
    sku: str
    quantity: int
    unit_price: Money
    gross: Money
    discount: Money
    net: Money
    tax: Money

    @property
    def total(self) -> Money:
        return self.net + self.tax


@dataclass(frozen=True)
class AppliedDiscount:
    kind: str
    amount: Money


@dataclass(frozen=True)
class Quote:
    currency: str
    region: str
    lines: Tuple[LineTotal, ...]
    applied: Tuple[AppliedDiscount, ...]

    @property
    def subtotal(self) -> Money:
        return Money.sum((line.gross for line in self.lines), self.currency)

    @property
    def discount_total(self) -> Money:
        return Money.sum((line.discount for line in self.lines), self.currency)

    @property
    def net_total(self) -> Money:
        return Money.sum((line.net for line in self.lines), self.currency)

    @property
    def tax_total(self) -> Money:
        return Money.sum((line.tax for line in self.lines), self.currency)

    @property
    def total(self) -> Money:
        return self.net_total + self.tax_total


def price(
    items: Sequence[Tuple[Product, int]],
    discounts: Sequence[Discount],
    tax_table: TaxTable,
    region: str,
    currency: str,
) -> Quote:
    """Price ``items`` (product, quantity) pairs.

    Discounts run in ascending priority (stable for ties). A discount amount
    for a line is capped at that line's current net so nets never go
    negative. Tax is computed per line on the final net.
    """
    currency = Money.zero(currency).currency
    lines: List[PricedLine] = []
    for index, (product, qty) in enumerate(items):
        if product.price.currency != currency:
            raise CurrencyMismatchError(currency, product.price.currency)
        if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
            raise ValueError(f"invalid quantity for {product.sku}: {qty!r}")
        lines.append(
            PricedLine(
                index=index,
                sku=product.sku,
                quantity=qty,
                unit_price=product.price,
                tax_category=product.tax_category,
                tags=product.tags,
            )
        )

    applied: List[AppliedDiscount] = []
    ordered = sorted(enumerate(discounts), key=lambda pair: (pair[1].priority, pair[0]))
    for _, discount in ordered:
        amounts = discount.line_amounts(tuple(lines))
        if len(amounts) != len(lines):
            raise ValueError(f"{discount.kind} returned {len(amounts)} amounts for {len(lines)} lines")
        taken = Money.zero(currency)
        updated = []
        for line, amount in zip(lines, amounts):
            if amount.currency != currency:
                raise CurrencyMismatchError(currency, amount.currency)
            if amount.is_negative():
                raise ValueError(f"{discount.kind} produced a negative discount")
            amount = amount.min(line.net)
            taken = taken + amount
            updated.append(line.with_net(line.net - amount))
        lines = updated
        if not taken.is_zero():
            applied.append(AppliedDiscount(discount.kind, taken))

    totals = []
    for line in lines:
        tax = tax_table.tax_for(line.net, region, line.tax_category)
        totals.append(
            LineTotal(
                sku=line.sku,
                quantity=line.quantity,
                unit_price=line.unit_price,
                gross=line.gross,
                discount=line.gross - line.net,
                net=line.net,
                tax=tax,
            )
        )
    return Quote(currency=currency, region=region, lines=tuple(totals), applied=tuple(applied))
