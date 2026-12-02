from decimal import ROUND_DOWN, Decimal

import pytest

from orderdesk.errors import CurrencyMismatchError, UnknownCurrencyError
from orderdesk.money import Money, minor_units, register_currency


def test_quantizes_to_minor_units():
    assert Money("1.005", "USD").amount == Decimal("1.01")
    assert Money("199.5", "JPY").amount == Decimal("200")
    assert Money("1.0005", "BHD").amount == Decimal("1.001")


def test_currency_code_is_case_insensitive():
    assert Money("1", "usd") == Money("1.00", "USD")


def test_rejects_floats_and_garbage():
    with pytest.raises(TypeError):
        Money(1.5, "USD")
    with pytest.raises(ValueError):
        Money("abc", "USD")
    with pytest.raises(ValueError):
        Money("NaN", "USD")


def test_unknown_currency():
    with pytest.raises(UnknownCurrencyError):
        Money("1", "XYZ")


def test_register_currency():
    register_currency("CLF", 4)
    assert minor_units("clf") == 4
    assert Money("1.23456", "CLF").amount == Decimal("1.2346")


def test_arithmetic_and_mismatch():
    a = Money("10.10", "USD")
    b = Money("0.95", "USD")
    assert a + b == Money("11.05", "USD")
    assert a - b == Money("9.15", "USD")
    assert -b == Money("-0.95", "USD")
    assert b * 3 == Money("2.85", "USD")
    assert 3 * b == Money("2.85", "USD")
    with pytest.raises(CurrencyMismatchError):
        a + Money("1", "EUR")


def test_multiply_with_rounding_mode():
    assert Money("0.99", "USD").multiply("0.5") == Money("0.50", "USD")
    assert Money("0.99", "USD").multiply("0.5", rounding=ROUND_DOWN) == Money("0.49", "USD")


def test_immutable():
    m = Money("1", "USD")
    with pytest.raises(AttributeError):
        m.amount = Decimal("2")


def test_minor_and_from_minor():
    assert Money("12.34", "USD").minor == 1234
    assert Money.from_minor(1234, "USD") == Money("12.34", "USD")
    assert Money("500", "JPY").minor == 500


def test_ordering():
    assert Money("1", "USD") < Money("2", "USD")
    assert max(Money("1", "USD"), Money("3", "USD")) == Money("3", "USD")


def test_allocate_sums_exactly():
    parts = Money("10.00", "USD").allocate([1, 1, 1])
    assert parts == [Money("3.34", "USD"), Money("3.33", "USD"), Money("3.33", "USD")]
    assert Money.sum(parts, "USD") == Money("10.00", "USD")


def test_allocate_largest_remainder():
    parts = Money("1.00", "USD").allocate(["0.2", "0.35", "0.45"])
    assert parts == [Money("0.20", "USD"), Money("0.35", "USD"), Money("0.45", "USD")]
    parts = Money("0.05", "USD").allocate([3, 7])
    # exact shares 1.5 and 3.5 cents: tie on remainder goes to the first entry
    assert parts == [Money("0.02", "USD"), Money("0.03", "USD")]


def test_allocate_negative_and_zero_ratio():
    parts = Money("-1.00", "USD").allocate([1, 0, 1])
    assert parts == [Money("-0.50", "USD"), Money("0", "USD"), Money("-0.50", "USD")]


def test_allocate_invalid():
    with pytest.raises(ValueError):
        Money("1", "USD").allocate([])
    with pytest.raises(ValueError):
        Money("1", "USD").allocate([0, 0])
    with pytest.raises(ValueError):
        Money("1", "USD").allocate([1, -1])


def test_str_and_repr():
    assert str(Money("3", "USD")) == "3.00 USD"
    assert repr(Money("3", "JPY")) == "Money('3', 'JPY')"
