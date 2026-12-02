"""Discount types and their registry.

New discount kinds are added by subclassing :class:`Discount` and decorating
the class with :func:`register_discount`. Every discount must be serializable
with :meth:`Discount.to_dict` and reconstructible via :func:`discount_from_dict`.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional, Sequence, Type, TypeVar

from .catalog import normalize_sku, normalize_tag
from .errors import DiscountError, UnknownDiscountError
from .lines import PricedLine
from .money import Money, to_decimal

_REGISTRY: Dict[str, Type["Discount"]] = {}

D = TypeVar("D", bound=Type["Discount"])


def register_discount(kind: str) -> Callable[[D], D]:
    def decorator(cls: D) -> D:
        if kind in _REGISTRY:
            raise DiscountError(f"discount kind already registered: {kind!r}")
        cls.kind = kind
        _REGISTRY[kind] = cls
        return cls

    return decorator


def available_discounts() -> List[str]:
    return sorted(_REGISTRY)


def discount_from_dict(data: Dict[str, Any]) -> "Discount":
    if not isinstance(data, dict):
        raise DiscountError("discount definition must be a mapping")
    params = dict(data)
    kind = params.pop("kind", None)
    if not isinstance(kind, str):
        raise DiscountError("discount definition requires a 'kind'")
    try:
        cls = _REGISTRY[kind]
    except KeyError:
        raise UnknownDiscountError(kind) from None
    try:
        return cls.from_params(**params)
    except TypeError as exc:
        raise DiscountError(f"invalid parameters for {kind!r}: {exc}") from None


class Discount:
    """Base class.

    Discounts are applied by the pricing engine in ascending ``priority``
    order (ties keep insertion order). Each discount sees the line nets left
    by earlier discounts.
    """

    kind: str = "base"
    priority: int = 100

    def line_amounts(self, lines: Sequence[PricedLine]) -> List[Money]:
        """Return the discount amount for each line (same order as ``lines``)."""
        raise NotImplementedError

    def to_dict(self) -> Dict[str, Any]:
        raise NotImplementedError

    @classmethod
    def from_params(cls, **params: Any) -> "Discount":
        return cls(**params)  # type: ignore[call-arg]

    def __eq__(self, other: object) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self.to_dict() == other.to_dict()  # type: ignore[union-attr]

    def __hash__(self) -> int:
        return hash(tuple(sorted((k, str(v)) for k, v in self.to_dict().items())))

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.to_dict()!r})"


def _check_priority(priority: Any) -> int:
    if isinstance(priority, bool) or not isinstance(priority, int):
        raise DiscountError("priority must be an int")
    return priority


@register_discount("percent")
class PercentOff(Discount):
    """Take ``percent`` % off every line, or only lines carrying ``tag``."""

    def __init__(self, percent: Any, tag: Optional[str] = None, priority: int = 100) -> None:
        try:
            value = to_decimal(percent)
        except (TypeError, ValueError) as exc:
            raise DiscountError(f"invalid percent: {exc}") from None
        if value <= 0 or value > 100:
            raise DiscountError("percent must be in (0, 100]")
        self.percent = value
        self.tag = normalize_tag(tag) if tag is not None else None
        self.priority = _check_priority(priority)

    def _eligible(self, line: PricedLine) -> bool:
        return self.tag is None or self.tag in line.tags

    def line_amounts(self, lines: Sequence[PricedLine]) -> List[Money]:
        rate = self.percent / Decimal(100)
        return [
            line.net * rate if self._eligible(line) else Money.zero(line.net.currency)
            for line in lines
        ]

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {"kind": self.kind, "percent": str(self.percent)}
        if self.tag is not None:
            data["tag"] = self.tag
        if self.priority != 100:
            data["priority"] = self.priority
        return data


@register_discount("fixed")
class FixedOff(Discount):
    """Take a fixed amount off the order, spread across lines by net value.

    Only applies when the order's current net subtotal is at least
    ``min_subtotal`` (if given). Never discounts more than the subtotal.
    """

    def __init__(
        self,
        amount: Any,
        currency: str,
        min_subtotal: Optional[Any] = None,
        priority: int = 200,
    ) -> None:
        try:
            self.amount = Money(to_decimal(amount), currency)
            self.min_subtotal = (
                Money(to_decimal(min_subtotal), currency) if min_subtotal is not None else None
            )
        except (TypeError, ValueError) as exc:
            raise DiscountError(f"invalid amount: {exc}") from None
        if self.amount.is_zero() or self.amount.is_negative():
            raise DiscountError("amount must be positive")
        if self.min_subtotal is not None and self.min_subtotal.is_negative():
            raise DiscountError("min_subtotal must not be negative")
        self.priority = _check_priority(priority)

    def line_amounts(self, lines: Sequence[PricedLine]) -> List[Money]:
        currency = self.amount.currency
        zeros = [Money.zero(currency) for _ in lines]
        if not lines:
            return zeros
        subtotal = Money.sum((line.net for line in lines), currency)
        if subtotal.is_zero():
            return zeros
        if self.min_subtotal is not None and subtotal < self.min_subtotal:
            return zeros
        to_take = self.amount.min(subtotal)
        return to_take.allocate([line.net.amount for line in lines])

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "kind": self.kind,
            "amount": str(self.amount.amount),
            "currency": self.amount.currency,
        }
        if self.min_subtotal is not None:
            data["min_subtotal"] = str(self.min_subtotal.amount)
        if self.priority != 200:
            data["priority"] = self.priority
        return data


@register_discount("bxgy")
class BuyXGetY(Discount):
    """For ``sku``: in every group of ``buy + free`` units, ``free`` are free."""

    def __init__(self, sku: str, buy: int, free: int, priority: int = 50) -> None:
        for name, value in (("buy", buy), ("free", free)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise DiscountError(f"{name} must be a positive int")
        try:
            self.sku = normalize_sku(sku)
        except (TypeError, ValueError) as exc:
            raise DiscountError(str(exc)) from None
        self.buy = buy
        self.free = free
        self.priority = _check_priority(priority)

    def line_amounts(self, lines: Sequence[PricedLine]) -> List[Money]:
        result = []
        for line in lines:
            if line.sku != self.sku:
                result.append(Money.zero(line.net.currency))
                continue
            free_units = (line.quantity // (self.buy + self.free)) * self.free
            result.append((line.unit_price * free_units).min(line.net))
        return result

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "kind": self.kind,
            "sku": self.sku,
            "buy": self.buy,
            "free": self.free,
        }
        if self.priority != 50:
            data["priority"] = self.priority
        return data
