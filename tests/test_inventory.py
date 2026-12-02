import pytest

from orderdesk.errors import InsufficientStockError
from orderdesk.inventory import Inventory


def test_receive_and_query(inventory):
    assert inventory.on_hand("TEE-02") == 7
    assert inventory.on_hand("tee-02", "EAST") == 3
    assert inventory.available("MUG-01") == 10
    assert inventory.warehouses("TEE-02") == ["east", "west"]
    assert inventory.on_hand("UNKNOWN") == 0


@pytest.mark.parametrize("qty", [0, -1, True, 1.5])
def test_invalid_quantities(qty):
    inv = Inventory()
    with pytest.raises((ValueError, TypeError)):
        inv.receive("X", qty)


def test_reserve_spans_warehouses_alphabetically(inventory):
    r = inventory.reserve("TEE-02", 5)
    assert r.allocations == (("east", 3), ("west", 2))
    assert r.quantity == 5
    assert inventory.available("TEE-02") == 2
    assert inventory.reserved("TEE-02", "west") == 2


def test_reserve_specific_warehouse(inventory):
    r = inventory.reserve("TEE-02", 4, warehouse="West")
    assert r.allocations == (("west", 4),)
    with pytest.raises(InsufficientStockError):
        inventory.reserve("TEE-02", 1, warehouse="west")


def test_reserve_is_all_or_nothing(inventory):
    with pytest.raises(InsufficientStockError) as info:
        inventory.reserve("TEE-02", 8)
    assert info.value.available == 7
    assert inventory.reserved("TEE-02") == 0


def test_release_and_commit(inventory):
    r = inventory.reserve("MUG-01", 4)
    inventory.release(r)
    assert inventory.available("MUG-01") == 10
    r = inventory.reserve("MUG-01", 4)
    inventory.commit(r)
    assert inventory.on_hand("MUG-01") == 6
    assert inventory.reserved("MUG-01") == 0
    with pytest.raises(ValueError):
        inventory.commit(r)


def test_adjust_cannot_go_below_reserved(inventory):
    inventory.reserve("BOOK-03", 2)
    with pytest.raises(InsufficientStockError):
        inventory.adjust("BOOK-03", -1)
    inventory.adjust("BOOK-03", 5)
    assert inventory.on_hand("BOOK-03") == 7


def test_event_log(inventory):
    r = inventory.reserve("PEN-04", 2)
    inventory.release(r)
    kinds = [e.kind for e in inventory.events[-2:]]
    assert kinds == ["reserve", "release"]
