# orderdesk

A small, dependency-free Python library for running a shop's back office:

| Module | What it does |
|---|---|
| `orderdesk.money` | Immutable `Money` with per-currency minor units, safe rounding and exact allocation |
| `orderdesk.catalog` | `Product` / `Catalog` with normalized SKUs, tags and tax categories |
| `orderdesk.inventory` | Multi-warehouse stock with all-or-nothing reservations, release and commit |
| `orderdesk.discounts` | Pluggable discount registry (`percent`, `fixed`, `bxgy`) with JSON-style round-tripping |
| `orderdesk.tax` | Region/category tax rates with hierarchical fallback (`US-CA-SF` → `US-CA` → `US` → `*`) |
| `orderdesk.pricing` | The pricing pipeline: gross → discounts (by priority) → net → per-line tax → total |
| `orderdesk.orders` | Order lifecycle state machine (draft → placed → paid → shipped / cancelled) |
| `orderdesk.io` | CSV catalog/tax import and pluggable quote exporters (`csv`, `json`) |
| `orderdesk.cli` | `orderdesk quote …` command-line front end |

## Quick start

```python
from orderdesk import Catalog, Inventory, Money, Order, PercentOff, Product, TaxTable

catalog = Catalog("USD", [Product("MUG-01", "Coffee mug", Money("12.50", "USD"))])
stock = Inventory()
stock.receive("MUG-01", 10)
taxes = TaxTable()
taxes.set_rate("US-CA", "*", "0.0725")

order = Order("A-1", catalog, stock, taxes, "US-CA")
order.add_item("MUG-01", 2)
order.apply_discount(PercentOff("10"))
quote = order.place()          # reserves stock
order.pay(quote.total)
order.ship()                   # consumes stock
print(quote.total)             # 24.13 USD
```

## Command line

```console
$ orderdesk quote --catalog examples/catalog.csv --taxes examples/taxes.csv \
    --region US-CA --item MUG-01=2 --item TEE-02 \
    --discount '{"kind": "percent", "percent": "10"}' --format csv
```

## Development

Requires Python 3.9+.

```console
python -m venv .venv
.venv/bin/activate            # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install -e .
pytest
```

### Extending

* **New discount kind** – subclass `Discount`, decorate with
  `@register_discount("name")`, implement `line_amounts()` and `to_dict()`.
  Amounts returned per line must be non-negative; the engine caps them at the
  line's current net.
* **New export format** – write a `Quote -> str` function and decorate it with
  `@register_exporter("name")`.

## License

MIT – see [LICENSE](LICENSE).
