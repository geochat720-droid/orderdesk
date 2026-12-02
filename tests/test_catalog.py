import pytest

from orderdesk import Catalog, Money, Product
from orderdesk.errors import CurrencyMismatchError, DuplicateProductError, ProductNotFoundError


def test_product_normalization():
    p = Product("  mug-01 ", " Mug ", Money("1", "USD"), " Standard ", {" Kitchen "})
    assert p.sku == "MUG-01"
    assert p.name == "Mug"
    assert p.tax_category == "standard"
    assert p.tags == frozenset({"kitchen"})
    assert p.has_tag("KITCHEN")


@pytest.mark.parametrize("sku", ["", "   ", "MUG 01"])
def test_invalid_sku(sku):
    with pytest.raises(ValueError):
        Product(sku, "Mug", Money("1", "USD"))


def test_negative_price_rejected():
    with pytest.raises(ValueError):
        Product("X", "X", Money("-1", "USD"))


def test_lookup_is_case_insensitive(catalog):
    assert catalog.get("mug-01").name == "Coffee mug"
    assert "tee-02" in catalog
    assert "nope" not in catalog
    assert 42 not in catalog


def test_duplicate_and_missing(catalog):
    with pytest.raises(DuplicateProductError):
        catalog.add(Product("mug-01", "Other", Money("1", "USD")))
    with pytest.raises(ProductNotFoundError):
        catalog.get("NOPE")
    with pytest.raises(ProductNotFoundError):
        catalog.remove("NOPE")


def test_currency_enforced(catalog):
    with pytest.raises(CurrencyMismatchError):
        catalog.add(Product("EURO", "Euro thing", Money("1", "EUR")))


def test_iteration_sorted_and_tags(catalog):
    assert [p.sku for p in catalog] == ["BOOK-03", "MUG-01", "PEN-04", "TEE-02"]
    assert [p.sku for p in catalog.by_tag("Kitchen")] == ["BOOK-03", "MUG-01"]
    assert len(catalog) == 4


def test_replace_and_remove(catalog):
    catalog.replace(Product("PEN-04", "Fancy pen", Money("5", "USD")))
    assert catalog.get("PEN-04").price == Money("5", "USD")
    removed = catalog.remove("pen-04")
    assert removed.name == "Fancy pen"
    with pytest.raises(ProductNotFoundError):
        catalog.replace(Product("PEN-04", "Pen", Money("1", "USD")))
