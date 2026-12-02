"""Fixed-precision money values.

A :class:`Money` is an immutable ``(amount, currency)`` pair whose amount is
always quantized to the currency's minor units (e.g. cents for USD, whole yen
for JPY). Floats are rejected to avoid binary rounding surprises.
"""

from __future__ import annotations

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Dict, Iterable, List, Sequence, Union

from .errors import CurrencyMismatchError, UnknownCurrencyError

Number = Union[int, str, Decimal]

_MINOR_UNITS: Dict[str, int] = {
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "BRL": 2,
    "CAD": 2,
    "JPY": 0,
    "KRW": 0,
    "BHD": 3,
    "KWD": 3,
}


def register_currency(code: str, minor_units: int) -> None:
    """Register (or override) a currency and its number of minor units."""
    if not code or not code.isalpha() or len(code) != 3:
        raise ValueError(f"invalid currency code: {code!r}")
    if not isinstance(minor_units, int) or minor_units < 0:
        raise ValueError("minor_units must be a non-negative int")
    _MINOR_UNITS[code.upper()] = minor_units


def minor_units(code: str) -> int:
    """Return the number of minor units for ``code``."""
    try:
        return _MINOR_UNITS[code.upper()]
    except KeyError:
        raise UnknownCurrencyError(code) from None


def _exponent(code: str) -> Decimal:
    return Decimal(1).scaleb(-minor_units(code))


def to_decimal(value: Number) -> Decimal:
    """Convert an int/str/Decimal to Decimal, rejecting floats and garbage."""
    if isinstance(value, bool):
        raise TypeError("booleans are not valid numbers")
    if isinstance(value, float):
        raise TypeError("floats are not accepted; use str or Decimal")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, (int, str)):
        try:
            result = Decimal(value.strip() if isinstance(value, str) else value)
        except InvalidOperation:
            raise ValueError(f"not a valid number: {value!r}") from None
    else:
        raise TypeError(f"unsupported numeric type: {type(value).__name__}")
    if not result.is_finite():
        raise ValueError(f"not a finite number: {value!r}")
    return result


class Money:
    """An immutable amount of a specific currency."""

    __slots__ = ("_amount", "_currency")

    def __init__(self, amount: Number, currency: str, rounding: str = ROUND_HALF_UP) -> None:
        code = currency.upper()
        exp = _exponent(code)
        object.__setattr__(self, "_currency", code)
        object.__setattr__(self, "_amount", to_decimal(amount).quantize(exp, rounding=rounding))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("Money is immutable")

    # -- accessors ---------------------------------------------------------
    @property
    def amount(self) -> Decimal:
        return self._amount

    @property
    def currency(self) -> str:
        return self._currency

    @property
    def minor(self) -> int:
        """The amount expressed as an integer number of minor units."""
        return int(self._amount.scaleb(minor_units(self._currency)))

    @classmethod
    def zero(cls, currency: str) -> "Money":
        return cls(0, currency)

    @classmethod
    def from_minor(cls, minor: int, currency: str) -> "Money":
        return cls(Decimal(minor).scaleb(-minor_units(currency)), currency)

    @classmethod
    def sum(cls, items: Iterable["Money"], currency: str) -> "Money":
        total = cls.zero(currency)
        for item in items:
            total = total + item
        return total

    # -- predicates --------------------------------------------------------
    def is_zero(self) -> bool:
        return self._amount == 0

    def is_negative(self) -> bool:
        return self._amount < 0

    # -- arithmetic --------------------------------------------------------
    def _check(self, other: object) -> "Money":
        if not isinstance(other, Money):
            raise TypeError(f"expected Money, got {type(other).__name__}")
        if other._currency != self._currency:
            raise CurrencyMismatchError(self._currency, other._currency)
        return other

    def __add__(self, other: "Money") -> "Money":
        other = self._check(other)
        return Money(self._amount + other._amount, self._currency)

    def __sub__(self, other: "Money") -> "Money":
        other = self._check(other)
        return Money(self._amount - other._amount, self._currency)

    def __neg__(self) -> "Money":
        return Money(-self._amount, self._currency)

    def __mul__(self, factor: Number) -> "Money":
        if isinstance(factor, Money):
            raise TypeError("cannot multiply Money by Money")
        return Money(self._amount * to_decimal(factor), self._currency)

    __rmul__ = __mul__

    def multiply(self, factor: Number, rounding: str = ROUND_HALF_UP) -> "Money":
        """Multiply with an explicit rounding mode."""
        return Money(self._amount * to_decimal(factor), self._currency, rounding=rounding)

    def min(self, other: "Money") -> "Money":
        other = self._check(other)
        return self if self._amount <= other._amount else other

    def allocate(self, ratios: Sequence[Number]) -> List["Money"]:
        """Split this amount proportionally to ``ratios`` without losing cents.

        Uses the largest-remainder method on minor units. Leftover units go to
        the entries with the largest fractional remainder; ties go to the
        earliest entry. The parts always sum exactly to ``self``.
        """
        weights = [to_decimal(r) for r in ratios]
        if not weights:
            raise ValueError("ratios must not be empty")
        if any(w < 0 for w in weights):
            raise ValueError("ratios must be non-negative")
        total_weight = sum(weights, Decimal(0))
        if total_weight == 0:
            raise ValueError("ratios must not all be zero")

        sign = -1 if self._amount < 0 else 1
        total_minor = abs(self.minor)
        exact = [Decimal(total_minor) * w / total_weight for w in weights]
        floors = [int(e.to_integral_value(rounding=ROUND_DOWN)) for e in exact]
        leftover = total_minor - sum(floors)
        order = sorted(range(len(weights)), key=lambda i: (-(exact[i] - floors[i]), i))
        for i in order[:leftover]:
            floors[i] += 1
        return [Money.from_minor(sign * f, self._currency) for f in floors]

    # -- comparison --------------------------------------------------------
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        return self._currency == other._currency and self._amount == other._amount

    def __hash__(self) -> int:
        return hash((self._amount, self._currency))

    def __lt__(self, other: "Money") -> bool:
        return self._amount < self._check(other)._amount

    def __le__(self, other: "Money") -> bool:
        return self._amount <= self._check(other)._amount

    def __gt__(self, other: "Money") -> bool:
        return self._amount > self._check(other)._amount

    def __ge__(self, other: "Money") -> bool:
        return self._amount >= self._check(other)._amount

    # -- display -----------------------------------------------------------
    def __repr__(self) -> str:
        return f"Money('{self._amount}', '{self._currency}')"

    def __str__(self) -> str:
        return f"{self._amount} {self._currency}"
