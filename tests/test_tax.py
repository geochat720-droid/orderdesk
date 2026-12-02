from decimal import Decimal

import pytest

from orderdesk import Money, TaxTable
from orderdesk.errors import TaxRuleNotFoundError
from orderdesk.tax import region_chain


def test_region_chain():
    assert region_chain("us-ca-sf") == ["US-CA-SF", "US-CA", "US"]


def test_lookup_order(taxes):
    assert taxes.rate_for("US-CA", "standard") == Decimal("0.0725")
    assert taxes.rate_for("US-CA-SF", "Books") == Decimal("0")
    assert taxes.rate_for("US-CA", "clothing") == Decimal("0.05")  # falls back to US/*
    assert taxes.rate_for("US-NY", "clothing") == Decimal("0")
    assert taxes.rate_for("US-TX", "standard") == Decimal("0.05")


def test_global_wildcard():
    t = TaxTable()
    t.set_rate("*", "food", "0.01")
    t.set_rate("*", "*", "0.2")
    assert t.rate_for("FR", "food") == Decimal("0.01")
    assert t.rate_for("FR", "other") == Decimal("0.2")


def test_missing_rule():
    with pytest.raises(TaxRuleNotFoundError):
        TaxTable().rate_for("BR", "standard")


@pytest.mark.parametrize("rate", ["-0.1", "1", "2"])
def test_invalid_rate(rate):
    with pytest.raises(ValueError):
        TaxTable().set_rate("US", "standard", rate)


def test_tax_for_rounds_half_up(taxes):
    # 12.50 * 0.0725 = 0.90625 -> 0.91
    assert taxes.tax_for(Money("12.50", "USD"), "US-CA", "standard") == Money("0.91", "USD")
