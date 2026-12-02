import pytest

from orderdesk import Catalog, Inventory, Money, Product, TaxTable


@pytest.fixture
def catalog():
    return Catalog(
        "USD",
        [
            Product("MUG-01", "Coffee mug", Money("12.50", "USD"), tags={"kitchen"}),
            Product("TEE-02", "T-shirt", Money("20.00", "USD"), "clothing", {"apparel", "sale"}),
            Product("BOOK-03", "Cookbook", Money("35.99", "USD"), "books", {"kitchen"}),
            Product("PEN-04", "Pen", Money("1.99", "USD")),
        ],
    )


@pytest.fixture
def taxes():
    table = TaxTable()
    table.set_rate("US", "*", "0.05")
    table.set_rate("US-CA", "standard", "0.0725")
    table.set_rate("US-CA", "books", "0")
    table.set_rate("US-NY", "clothing", "0")
    return table


@pytest.fixture
def inventory():
    inv = Inventory()
    inv.receive("MUG-01", 10)
    inv.receive("TEE-02", 3, "east")
    inv.receive("TEE-02", 4, "west")
    inv.receive("BOOK-03", 2)
    inv.receive("PEN-04", 100)
    return inv
