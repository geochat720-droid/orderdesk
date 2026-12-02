"""Command-line interface.

Example::

    orderdesk quote --catalog products.csv --taxes taxes.csv --currency USD \\
        --region US-CA --item MUG-01=2 --item TEE-02 \\
        --discount '{"kind": "percent", "percent": "10"}' --format json
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional, Sequence, TextIO, Tuple

from . import __version__
from .discounts import Discount, available_discounts, discount_from_dict
from .errors import OrderdeskError
from .io import available_exporters, export_quote, load_catalog_csv, load_tax_csv
from .pricing import price


def parse_item(text: str) -> Tuple[str, int]:
    """``"SKU=3"`` → ``("SKU", 3)``; a bare ``"SKU"`` means quantity 1."""
    sku, sep, qty_text = text.partition("=")
    if not sku.strip():
        raise argparse.ArgumentTypeError(f"invalid item {text!r}")
    if not sep:
        return sku.strip(), 1
    try:
        qty = int(qty_text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid quantity in {text!r}") from None
    if qty <= 0:
        raise argparse.ArgumentTypeError(f"quantity must be positive in {text!r}")
    return sku.strip(), qty


def parse_discount(text: str) -> Discount:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise argparse.ArgumentTypeError(f"discount is not valid JSON: {exc.msg}") from None
    try:
        return discount_from_dict(data)
    except OrderdeskError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="orderdesk", description="Price orders from a CSV catalog.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    quote = sub.add_parser("quote", help="price a basket of items")
    quote.add_argument("--catalog", required=True, help="catalog CSV file")
    quote.add_argument("--taxes", required=True, help="tax rates CSV file")
    quote.add_argument("--currency", default="USD")
    quote.add_argument("--region", required=True)
    quote.add_argument("--item", dest="items", action="append", type=parse_item, required=True,
                       metavar="SKU[=QTY]")
    quote.add_argument("--discount", dest="discounts", action="append", type=parse_discount,
                       default=[], metavar="JSON",
                       help=f"discount definition; kinds: {', '.join(available_discounts())}")
    quote.add_argument("--format", default="csv", choices=available_exporters())

    sub.add_parser("discounts", help="list available discount kinds")
    return parser


def _merge_items(items: Sequence[Tuple[str, int]]) -> List[Tuple[str, int]]:
    merged: dict = {}
    for sku, qty in items:
        key = sku.strip().upper()
        merged[key] = merged.get(key, 0) + qty
    return list(merged.items())


def main(argv: Optional[Sequence[str]] = None, stdout: TextIO = None, stderr: TextIO = None) -> int:
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    args = build_parser().parse_args(argv)

    if args.command == "discounts":
        for kind in available_discounts():
            print(kind, file=stdout)
        return 0

    try:
        with open(args.catalog, newline="", encoding="utf-8") as fh:
            catalog = load_catalog_csv(fh, args.currency)
        with open(args.taxes, newline="", encoding="utf-8") as fh:
            taxes = load_tax_csv(fh)
        items = [(catalog.get(sku), qty) for sku, qty in _merge_items(args.items)]
        quote = price(items, args.discounts, taxes, args.region, catalog.currency)
        stdout.write(export_quote(quote, args.format))
    except (OrderdeskError, OSError) as exc:
        print(f"error: {exc}", file=stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
