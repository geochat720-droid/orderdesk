import pytest

from orderdesk import BuyXGetY, FixedOff, Money, PercentOff, Product, price
from orderdesk.errors import CurrencyMismatchError


def usd(x):
    return Money(x, "USD")


def test_no_discounts(catalog, taxes):
    q = price([(catalog.get("MUG-01"), 2), (catalog.get("BOOK-03"), 1)], [], taxes, "US-CA", "USD")
    assert q.subtotal == usd("60.99")
    assert [line.tax for line in q.lines] == [usd("1.81"), usd("0")]
    assert q.total == usd("62.80")
    assert q.applied == ()


def test_discounts_apply_in_priority_order(catalog, taxes):
    items = [(catalog.get("TEE-02"), 3)]  # 60.00
    # bxgy (priority 50) runs first even though listed last: 60 - 20 = 40,
    # then 10% -> 36, then fixed 5 -> 31
    q = price(items, [FixedOff("5", "USD"), PercentOff("10"), BuyXGetY("TEE-02", 2, 1)],
              taxes, "US-NY", "USD")
    assert [a.kind for a in q.applied] == ["bxgy", "percent", "fixed"]
    assert [a.amount for a in q.applied] == [usd("20.00"), usd("4.00"), usd("5.00")]
    assert q.net_total == usd("31.00")
    assert q.tax_total == usd("0")


def test_tie_keeps_input_order(catalog, taxes):
    items = [(catalog.get("PEN-04"), 10)]  # 19.90
    q = price(items, [PercentOff("50"), PercentOff("10")], taxes, "US", "USD")
    assert [a.amount for a in q.applied] == [usd("9.95"), usd("1.00")]


def test_net_never_negative(catalog, taxes):
    q = price([(catalog.get("PEN-04"), 1)], [FixedOff("100", "USD")], taxes, "US", "USD")
    assert q.net_total == usd("0")
    assert q.discount_total == usd("1.99")


def test_tax_on_discounted_net(catalog, taxes):
    q = price([(catalog.get("MUG-01"), 1)], [PercentOff("20")], taxes, "US-CA", "USD")
    # net 10.00 -> tax 0.725 -> 0.73
    assert q.lines[0].tax == usd("0.73")
    assert q.total == usd("10.73")


def test_currency_mismatch(taxes):
    with pytest.raises(CurrencyMismatchError):
        price([(Product("E", "E", Money("1", "EUR")), 1)], [], taxes, "US", "USD")


@pytest.mark.parametrize("qty", [0, -2, True])
def test_invalid_quantity(catalog, taxes, qty):
    with pytest.raises(ValueError):
        price([(catalog.get("PEN-04"), qty)], [], taxes, "US", "USD")
