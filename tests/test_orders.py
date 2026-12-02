import pytest

from orderdesk import Money, Order, OrderStatus, PercentOff
from orderdesk.errors import (
    InsufficientStockError,
    InvalidTransitionError,
    OrderStateError,
    PaymentMismatchError,
)


@pytest.fixture
def order(catalog, inventory, taxes):
    return Order("A-1", catalog, inventory, taxes, "us-ca")


def test_add_merge_and_remove(order):
    order.add_item("mug-01", 2)
    order.add_item("MUG-01")
    order.add_item("PEN-04", 5)
    order.remove_item("pen-04", 2)
    assert order.items == [("MUG-01", 3), ("PEN-04", 3)]
    order.remove_item("PEN-04")
    assert order.items == [("MUG-01", 3)]


def test_duplicate_discount_ignored(order):
    order.apply_discount(PercentOff("10"))
    order.apply_discount(PercentOff("10"))
    assert len(order.discounts) == 1


def test_full_lifecycle(order, inventory):
    order.add_item("TEE-02", 5)
    quote = order.place()
    assert order.status is OrderStatus.PLACED
    assert inventory.available("TEE-02") == 2
    order.pay(quote.total)
    order.ship()
    assert order.status is OrderStatus.SHIPPED
    assert inventory.on_hand("TEE-02") == 2
    assert inventory.reserved("TEE-02") == 0
    assert [t.value for _, t in order.history] == ["placed", "paid", "shipped"]


def test_place_is_atomic(order, inventory):
    order.add_item("MUG-01", 1)
    order.add_item("BOOK-03", 5)  # only 2 in stock
    with pytest.raises(InsufficientStockError):
        order.place()
    assert order.status is OrderStatus.DRAFT
    assert inventory.reserved("MUG-01") == 0


def test_cannot_place_empty(order):
    with pytest.raises(OrderStateError):
        order.place()


def test_edits_locked_after_place(order):
    order.add_item("PEN-04")
    order.place()
    with pytest.raises(OrderStateError):
        order.add_item("PEN-04")
    with pytest.raises(OrderStateError):
        order.apply_discount(PercentOff("5"))


def test_payment_must_match(order):
    order.add_item("PEN-04")
    order.place()
    with pytest.raises(PaymentMismatchError):
        order.pay(Money("1.00", "USD"))
    assert order.status is OrderStatus.PLACED


def test_cancel_paid_order_releases_and_refunds(order, inventory):
    order.add_item("MUG-01", 4)
    quote = order.place()
    order.pay(quote.total)
    order.cancel()
    assert order.status is OrderStatus.CANCELLED
    assert inventory.available("MUG-01") == 10
    assert order.refund_due == quote.total


def test_invalid_transitions(order):
    with pytest.raises(InvalidTransitionError):
        order.ship()
    order.cancel()
    with pytest.raises(InvalidTransitionError):
        order.place()
    with pytest.raises(InvalidTransitionError):
        order.cancel()
