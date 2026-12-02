"""orderdesk: a small library for catalogs, stock, discounts, tax and orders."""

__version__ = "0.3.0"

from .catalog import Catalog, Product
from .discounts import BuyXGetY, Discount, FixedOff, PercentOff, discount_from_dict, register_discount
from .errors import OrderdeskError
from .inventory import Inventory, Reservation
from .money import Money
from .orders import Order, OrderStatus
from .pricing import Quote, price
from .tax import TaxTable

__all__ = [
    "BuyXGetY",
    "Catalog",
    "Discount",
    "FixedOff",
    "Inventory",
    "Money",
    "Order",
    "OrderStatus",
    "PercentOff",
    "Product",
    "Quote",
    "Reservation",
    "OrderdeskError",
    "TaxTable",
    "discount_from_dict",
    "price",
    "register_discount",
]
