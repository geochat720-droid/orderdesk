"""Exception hierarchy for orderdesk.

Every error raised deliberately by the library derives from
:class:`OrderdeskError`, so callers (and the CLI) can catch a single type.
"""

from __future__ import annotations


class OrderdeskError(Exception):
    """Base class for all orderdesk errors."""


class UnknownCurrencyError(OrderdeskError):
    def __init__(self, code: str) -> None:
        super().__init__(f"unknown currency: {code!r}")
        self.code = code


class CurrencyMismatchError(OrderdeskError):
    def __init__(self, left: str, right: str) -> None:
        super().__init__(f"currency mismatch: {left} vs {right}")
        self.left = left
        self.right = right


class ProductNotFoundError(OrderdeskError):
    def __init__(self, sku: str) -> None:
        super().__init__(f"product not found: {sku}")
        self.sku = sku


class DuplicateProductError(OrderdeskError):
    def __init__(self, sku: str) -> None:
        super().__init__(f"duplicate product: {sku}")
        self.sku = sku


class InsufficientStockError(OrderdeskError):
    def __init__(self, sku: str, requested: int, available: int) -> None:
        super().__init__(
            f"insufficient stock for {sku}: requested {requested}, available {available}"
        )
        self.sku = sku
        self.requested = requested
        self.available = available


class OrderStateError(OrderdeskError):
    """Raised when an operation is not allowed in the order's current status."""


class InvalidTransitionError(OrderStateError):
    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"cannot transition order from {current} to {target}")
        self.current = current
        self.target = target


class PaymentMismatchError(OrderdeskError):
    def __init__(self, expected: object, received: object) -> None:
        super().__init__(f"payment mismatch: expected {expected}, received {received}")
        self.expected = expected
        self.received = received


class DiscountError(OrderdeskError):
    """Raised for invalid discount definitions."""


class UnknownDiscountError(DiscountError):
    def __init__(self, kind: str) -> None:
        super().__init__(f"unknown discount kind: {kind!r}")
        self.kind = kind


class TaxRuleNotFoundError(OrderdeskError):
    def __init__(self, region: str, category: str) -> None:
        super().__init__(f"no tax rule for region={region!r} category={category!r}")
        self.region = region
        self.category = category


class CatalogImportError(OrderdeskError):
    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line


class UnknownExporterError(OrderdeskError):
    def __init__(self, fmt: str) -> None:
        super().__init__(f"unknown export format: {fmt!r}")
        self.fmt = fmt
