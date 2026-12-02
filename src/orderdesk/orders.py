"""Orders and their lifecycle.

Status flow::

    DRAFT ──place──▶ PLACED ──pay──▶ PAID ──ship──▶ SHIPPED
      │                │               │
      └────cancel──────┴─────cancel────┘──▶ CANCELLED

* Items and discounts can only be changed while the order is a DRAFT.
* ``place`` reserves stock for every line (all-or-nothing).
* ``cancel`` releases any reservations; cancelling a PAID order records the
  paid amount as ``refund_due``.
* ``ship`` commits the reservations, consuming the stock.
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional, Tuple

from .catalog import Catalog, normalize_sku
from .discounts import Discount
from .errors import InvalidTransitionError, OrderStateError, PaymentMismatchError
from .inventory import Inventory, Reservation
from .money import Money
from .pricing import Quote, price
from .tax import TaxTable, normalize_region


class OrderStatus(str, Enum):
    DRAFT = "draft"
    PLACED = "placed"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


_TRANSITIONS: Dict[OrderStatus, Tuple[OrderStatus, ...]] = {
    OrderStatus.DRAFT: (OrderStatus.PLACED, OrderStatus.CANCELLED),
    OrderStatus.PLACED: (OrderStatus.PAID, OrderStatus.CANCELLED),
    OrderStatus.PAID: (OrderStatus.SHIPPED, OrderStatus.CANCELLED),
    OrderStatus.SHIPPED: (),
    OrderStatus.CANCELLED: (),
}


def can_transition(current: OrderStatus, target: OrderStatus) -> bool:
    return target in _TRANSITIONS[current]


class Order:
    def __init__(
        self,
        order_id: str,
        catalog: Catalog,
        inventory: Inventory,
        tax_table: TaxTable,
        region: str,
    ) -> None:
        if not order_id or not order_id.strip():
            raise ValueError("order_id must not be empty")
        self.order_id = order_id.strip()
        self.catalog = catalog
        self.inventory = inventory
        self.tax_table = tax_table
        self.region = normalize_region(region)
        self.status = OrderStatus.DRAFT
        self.history: List[Tuple[OrderStatus, OrderStatus]] = []
        self.paid: Optional[Money] = None
        self.refund_due: Optional[Money] = None
        self._items: Dict[str, int] = {}
        self._discounts: List[Discount] = []
        self._reservations: List[Reservation] = []

    # -- editing -----------------------------------------------------------
    def _require_draft(self, action: str) -> None:
        if self.status is not OrderStatus.DRAFT:
            raise OrderStateError(f"cannot {action} an order in status {self.status.value}")

    @property
    def items(self) -> List[Tuple[str, int]]:
        return list(self._items.items())

    @property
    def discounts(self) -> List[Discount]:
        return list(self._discounts)

    @property
    def reservations(self) -> List[Reservation]:
        return list(self._reservations)

    def add_item(self, sku: str, qty: int = 1) -> None:
        self._require_draft("modify")
        if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
            raise ValueError("quantity must be a positive int")
        product = self.catalog.get(sku)
        self._items[product.sku] = self._items.get(product.sku, 0) + qty

    def remove_item(self, sku: str, qty: Optional[int] = None) -> None:
        """Remove ``qty`` units of ``sku`` (all units when ``qty`` is None)."""
        self._require_draft("modify")
        key = normalize_sku(sku)
        if key not in self._items:
            raise KeyError(key)
        if qty is None or qty >= self._items[key]:
            del self._items[key]
            return
        if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
            raise ValueError("quantity must be a positive int")
        self._items[key] -= qty

    def apply_discount(self, discount: Discount) -> None:
        self._require_draft("modify")
        if discount in self._discounts:
            return
        self._discounts.append(discount)

    def clear_discounts(self) -> None:
        self._require_draft("modify")
        self._discounts.clear()

    # -- pricing -----------------------------------------------------------
    def quote(self) -> Quote:
        items = [(self.catalog.get(sku), qty) for sku, qty in self._items.items()]
        return price(items, self._discounts, self.tax_table, self.region, self.catalog.currency)

    # -- lifecycle ---------------------------------------------------------
    def _transition(self, target: OrderStatus) -> None:
        if not can_transition(self.status, target):
            raise InvalidTransitionError(self.status.value, target.value)
        self.history.append((self.status, target))
        self.status = target

    def place(self) -> Quote:
        if not can_transition(self.status, OrderStatus.PLACED):
            raise InvalidTransitionError(self.status.value, OrderStatus.PLACED.value)
        if not self._items:
            raise OrderStateError("cannot place an empty order")
        quote = self.quote()  # fail before reserving if pricing is impossible
        made: List[Reservation] = []
        try:
            for sku, qty in self._items.items():
                made.append(self.inventory.reserve(sku, qty))
        except Exception:
            for reservation in made:
                self.inventory.release(reservation)
            raise
        self._reservations = made
        self._transition(OrderStatus.PLACED)
        return quote

    def pay(self, amount: Money) -> None:
        if not can_transition(self.status, OrderStatus.PAID):
            raise InvalidTransitionError(self.status.value, OrderStatus.PAID.value)
        expected = self.quote().total
        if amount != expected:
            raise PaymentMismatchError(expected, amount)
        self.paid = amount
        self._transition(OrderStatus.PAID)

    def ship(self) -> None:
        if not can_transition(self.status, OrderStatus.SHIPPED):
            raise InvalidTransitionError(self.status.value, OrderStatus.SHIPPED.value)
        for reservation in self._reservations:
            self.inventory.commit(reservation)
        self._reservations = []
        self._transition(OrderStatus.SHIPPED)

    def cancel(self) -> None:
        if not can_transition(self.status, OrderStatus.CANCELLED):
            raise InvalidTransitionError(self.status.value, OrderStatus.CANCELLED.value)
        for reservation in self._reservations:
            self.inventory.release(reservation)
        self._reservations = []
        if self.status is OrderStatus.PAID:
            self.refund_due = self.paid
        self._transition(OrderStatus.CANCELLED)
