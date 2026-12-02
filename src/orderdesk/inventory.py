"""Multi-warehouse stock tracking with reservations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .catalog import normalize_sku
from .errors import InsufficientStockError

DEFAULT_WAREHOUSE = "main"


def _check_qty(qty: int) -> int:
    if isinstance(qty, bool) or not isinstance(qty, int):
        raise TypeError("quantity must be an int")
    if qty <= 0:
        raise ValueError("quantity must be positive")
    return qty


def _normalize_warehouse(name: str) -> str:
    normalized = name.strip().lower()
    if not normalized:
        raise ValueError("warehouse name must not be empty")
    return normalized


@dataclass(frozen=True)
class StockEvent:
    kind: str  # "receive" | "reserve" | "release" | "commit" | "adjust"
    sku: str
    warehouse: str
    quantity: int


@dataclass(frozen=True)
class Reservation:
    """Stock held for a SKU, possibly spread across several warehouses."""

    sku: str
    allocations: Tuple[Tuple[str, int], ...]

    @property
    def quantity(self) -> int:
        return sum(q for _, q in self.allocations)


class Inventory:
    def __init__(self) -> None:
        self._on_hand: Dict[Tuple[str, str], int] = {}
        self._reserved: Dict[Tuple[str, str], int] = {}
        self.events: List[StockEvent] = []

    # -- queries -----------------------------------------------------------
    def warehouses(self, sku: Optional[str] = None) -> List[str]:
        if sku is None:
            names = {wh for _, wh in self._on_hand}
        else:
            key = normalize_sku(sku)
            names = {wh for s, wh in self._on_hand if s == key}
        return sorted(names)

    def _sum(self, table: Dict[Tuple[str, str], int], sku: str, warehouse: Optional[str]) -> int:
        key = normalize_sku(sku)
        if warehouse is not None:
            return table.get((key, _normalize_warehouse(warehouse)), 0)
        return sum(q for (s, _), q in table.items() if s == key)

    def on_hand(self, sku: str, warehouse: Optional[str] = None) -> int:
        return self._sum(self._on_hand, sku, warehouse)

    def reserved(self, sku: str, warehouse: Optional[str] = None) -> int:
        return self._sum(self._reserved, sku, warehouse)

    def available(self, sku: str, warehouse: Optional[str] = None) -> int:
        return self.on_hand(sku, warehouse) - self.reserved(sku, warehouse)

    # -- mutations ---------------------------------------------------------
    def receive(self, sku: str, qty: int, warehouse: str = DEFAULT_WAREHOUSE) -> None:
        key = (normalize_sku(sku), _normalize_warehouse(warehouse))
        _check_qty(qty)
        self._on_hand[key] = self._on_hand.get(key, 0) + qty
        self.events.append(StockEvent("receive", key[0], key[1], qty))

    def adjust(self, sku: str, delta: int, warehouse: str = DEFAULT_WAREHOUSE) -> None:
        """Apply a stock-count correction. Cannot push on-hand below reserved."""
        if isinstance(delta, bool) or not isinstance(delta, int):
            raise TypeError("delta must be an int")
        if delta == 0:
            return
        key = (normalize_sku(sku), _normalize_warehouse(warehouse))
        new_on_hand = self._on_hand.get(key, 0) + delta
        held = self._reserved.get(key, 0)
        if new_on_hand < held:
            raise InsufficientStockError(key[0], -delta, self._on_hand.get(key, 0) - held)
        self._on_hand[key] = new_on_hand
        self.events.append(StockEvent("adjust", key[0], key[1], delta))

    def reserve(self, sku: str, qty: int, warehouse: Optional[str] = None) -> Reservation:
        """Hold ``qty`` units of ``sku``.

        With an explicit ``warehouse`` only that warehouse is used. Otherwise
        stock is taken greedily from warehouses in alphabetical order. Either
        the whole quantity is reserved or nothing changes.
        """
        key_sku = normalize_sku(sku)
        _check_qty(qty)
        if warehouse is not None:
            candidates = [_normalize_warehouse(warehouse)]
        else:
            candidates = self.warehouses(key_sku)

        plan: List[Tuple[str, int]] = []
        remaining = qty
        for wh in candidates:
            if remaining == 0:
                break
            free = self.available(key_sku, wh)
            take = min(free, remaining)
            if take > 0:
                plan.append((wh, take))
                remaining -= take
        if remaining > 0:
            available = sum(self.available(key_sku, wh) for wh in candidates)
            raise InsufficientStockError(key_sku, qty, available)

        for wh, take in plan:
            k = (key_sku, wh)
            self._reserved[k] = self._reserved.get(k, 0) + take
            self.events.append(StockEvent("reserve", key_sku, wh, take))
        return Reservation(key_sku, tuple(plan))

    def release(self, reservation: Reservation) -> None:
        """Return reserved stock to the available pool."""
        for wh, take in reservation.allocations:
            k = (reservation.sku, wh)
            held = self._reserved.get(k, 0)
            if held < take:
                raise ValueError(f"reservation for {reservation.sku}@{wh} exceeds held stock")
        for wh, take in reservation.allocations:
            k = (reservation.sku, wh)
            self._reserved[k] -= take
            self.events.append(StockEvent("release", reservation.sku, wh, take))

    def commit(self, reservation: Reservation) -> None:
        """Consume reserved stock (e.g. when the goods ship)."""
        for wh, take in reservation.allocations:
            k = (reservation.sku, wh)
            if self._reserved.get(k, 0) < take:
                raise ValueError(f"reservation for {reservation.sku}@{wh} exceeds held stock")
        for wh, take in reservation.allocations:
            k = (reservation.sku, wh)
            self._reserved[k] -= take
            self._on_hand[k] -= take
            self.events.append(StockEvent("commit", reservation.sku, wh, take))
