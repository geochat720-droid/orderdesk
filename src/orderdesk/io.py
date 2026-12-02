"""CSV import and pluggable quote exporters."""

from __future__ import annotations

import csv
import io
import json
from typing import Callable, Dict, List, TextIO, Union

from .catalog import Catalog, Product
from .errors import CatalogImportError, OrderdeskError, UnknownExporterError
from .money import Money
from .pricing import Quote
from .tax import TaxTable

Source = Union[str, TextIO]

CATALOG_COLUMNS = ("sku", "name", "price")
TAX_COLUMNS = ("region", "category", "rate")


def _reader(source: Source) -> csv.DictReader:
    stream = io.StringIO(source) if isinstance(source, str) else source
    return csv.DictReader(stream)


def _check_header(reader: csv.DictReader, required: tuple) -> None:
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in required if c not in header]
    if missing:
        raise CatalogImportError(1, f"missing column(s): {', '.join(missing)}")
    reader.fieldnames = header


def load_catalog_csv(source: Source, currency: str) -> Catalog:
    """Build a :class:`Catalog` from CSV text or a file object.

    Required columns: ``sku``, ``name``, ``price``. Optional: ``tax_category``
    (default ``standard``) and ``tags`` (separated by ``;``). Blank lines are
    skipped. Errors report the 1-based physical line number.
    """
    reader = _reader(source)
    _check_header(reader, CATALOG_COLUMNS)
    catalog = Catalog(currency)
    for row in reader:
        line = reader.line_num
        values = {k: (v or "").strip() for k, v in row.items() if k is not None}
        if not any(values.values()):
            continue
        try:
            tags = [t for t in values.get("tags", "").split(";") if t.strip()]
            product = Product(
                sku=values["sku"],
                name=values["name"],
                price=Money(values["price"], currency),
                tax_category=values.get("tax_category") or "standard",
                tags=frozenset(tags),
            )
            catalog.add(product)
        except (OrderdeskError, ValueError, TypeError) as exc:
            raise CatalogImportError(line, str(exc)) from None
    return catalog


def load_tax_csv(source: Source) -> TaxTable:
    """Build a :class:`TaxTable` from CSV with ``region,category,rate`` columns."""
    reader = _reader(source)
    _check_header(reader, TAX_COLUMNS)
    table = TaxTable()
    for row in reader:
        line = reader.line_num
        values = {k: (v or "").strip() for k, v in row.items() if k is not None}
        if not any(values.values()):
            continue
        try:
            table.set_rate(values["region"], values["category"], values["rate"])
        except (ValueError, TypeError) as exc:
            raise CatalogImportError(line, str(exc)) from None
    return table


# -- exporters -------------------------------------------------------------

Exporter = Callable[[Quote], str]
_EXPORTERS: Dict[str, Exporter] = {}


def register_exporter(fmt: str) -> Callable[[Exporter], Exporter]:
    def decorator(func: Exporter) -> Exporter:
        _EXPORTERS[fmt] = func
        return func

    return decorator


def available_exporters() -> List[str]:
    return sorted(_EXPORTERS)


def export_quote(quote: Quote, fmt: str) -> str:
    try:
        exporter = _EXPORTERS[fmt]
    except KeyError:
        raise UnknownExporterError(fmt) from None
    return exporter(quote)


QUOTE_COLUMNS = ("sku", "quantity", "unit_price", "gross", "discount", "net", "tax", "total")


@register_exporter("csv")
def _export_csv(quote: Quote) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(QUOTE_COLUMNS)
    for line in quote.lines:
        writer.writerow(
            [
                line.sku,
                line.quantity,
                line.unit_price.amount,
                line.gross.amount,
                line.discount.amount,
                line.net.amount,
                line.tax.amount,
                line.total.amount,
            ]
        )
    writer.writerow(
        [
            "TOTAL",
            sum(line.quantity for line in quote.lines),
            "",
            quote.subtotal.amount,
            quote.discount_total.amount,
            quote.net_total.amount,
            quote.tax_total.amount,
            quote.total.amount,
        ]
    )
    return out.getvalue()


@register_exporter("json")
def _export_json(quote: Quote) -> str:
    def m(money: Money) -> str:
        return str(money.amount)

    data = {
        "currency": quote.currency,
        "region": quote.region,
        "lines": [
            {
                "sku": line.sku,
                "quantity": line.quantity,
                "unit_price": m(line.unit_price),
                "gross": m(line.gross),
                "discount": m(line.discount),
                "net": m(line.net),
                "tax": m(line.tax),
                "total": m(line.total),
            }
            for line in quote.lines
        ],
        "discounts": [{"kind": a.kind, "amount": m(a.amount)} for a in quote.applied],
        "subtotal": m(quote.subtotal),
        "discount_total": m(quote.discount_total),
        "tax_total": m(quote.tax_total),
        "total": m(quote.total),
    }
    return json.dumps(data, indent=2) + "\n"
