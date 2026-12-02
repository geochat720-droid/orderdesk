"""Line-item value objects shared by discounts and the pricing engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import FrozenSet

from .money import Money


@dataclass(frozen=True)
class PricedLine:
    """A snapshot of one order line while discounts are being applied.

    ``net`` is the line amount after every discount applied so far; discounts
    receive these snapshots and must never return more than ``net`` per line.
    """

    index: int
    sku: str
    quantity: int
    unit_price: Money
    tax_category: str
    tags: FrozenSet[str] = field(default_factory=frozenset)
    net: Money = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.net is None:
            object.__setattr__(self, "net", self.gross)

    @property
    def gross(self) -> Money:
        return self.unit_price * self.quantity

    def with_net(self, net: Money) -> "PricedLine":
        return PricedLine(
            index=self.index,
            sku=self.sku,
            quantity=self.quantity,
            unit_price=self.unit_price,
            tax_category=self.tax_category,
            tags=self.tags,
            net=net,
        )
