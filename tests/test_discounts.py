import pytest

from orderdesk import Money
from orderdesk.discounts import (
    BuyXGetY,
    FixedOff,
    PercentOff,
    available_discounts,
    discount_from_dict,
)
from orderdesk.errors import DiscountError, UnknownDiscountError
from orderdesk.lines import PricedLine


def line(index, sku, qty, unit, tags=()):
    return PricedLine(index, sku, qty, Money(unit, "USD"), "standard", frozenset(tags))


def test_registry_lists_builtins():
    assert available_discounts() == ["bxgy", "fixed", "percent"]


def test_percent_off_all_and_tagged():
    lines = [line(0, "A", 1, "10.00", {"sale"}), line(1, "B", 2, "5.55")]
    assert PercentOff("10").line_amounts(lines) == [Money("1.00", "USD"), Money("1.11", "USD")]
    assert PercentOff("10", tag="SALE").line_amounts(lines) == [
        Money("1.00", "USD"),
        Money("0", "USD"),
    ]


@pytest.mark.parametrize("percent", ["0", "-5", "100.01", "abc"])
def test_percent_validation(percent):
    with pytest.raises(DiscountError):
        PercentOff(percent)


def test_fixed_off_allocates_by_net():
    lines = [line(0, "A", 1, "30.00"), line(1, "B", 1, "10.00")]
    assert FixedOff("10", "USD").line_amounts(lines) == [Money("7.50", "USD"), Money("2.50", "USD")]


def test_fixed_off_threshold_and_cap():
    lines = [line(0, "A", 1, "3.00")]
    assert FixedOff("5", "USD", min_subtotal="10").line_amounts(lines) == [Money("0", "USD")]
    assert FixedOff("5", "USD").line_amounts(lines) == [Money("3.00", "USD")]


def test_bxgy():
    lines = [line(0, "A", 7, "2.00"), line(1, "B", 7, "2.00")]
    # buy 2 get 1: 7 units -> 2 full groups -> 2 free
    assert BuyXGetY("a", 2, 1).line_amounts(lines) == [Money("4.00", "USD"), Money("0", "USD")]


def test_round_trip_serialization():
    for d in [
        PercentOff("12.5", tag="sale", priority=10),
        FixedOff("5", "USD", min_subtotal="50"),
        BuyXGetY("MUG-01", 3, 1),
    ]:
        assert discount_from_dict(d.to_dict()) == d


def test_from_dict_errors():
    with pytest.raises(UnknownDiscountError):
        discount_from_dict({"kind": "mystery"})
    with pytest.raises(DiscountError):
        discount_from_dict({"percent": "10"})
    with pytest.raises(DiscountError):
        discount_from_dict({"kind": "percent", "bogus": 1})
