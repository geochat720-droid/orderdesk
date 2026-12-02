import io
import json

import pytest

from orderdesk import Money, PercentOff, price
from orderdesk.cli import main
from orderdesk.errors import CatalogImportError, UnknownExporterError
from orderdesk.io import available_exporters, export_quote, load_catalog_csv, load_tax_csv

CATALOG_CSV = """sku,name,price,tax_category,tags
mug-01,Coffee mug,12.50,,kitchen
TEE-02,T-shirt,20.00,clothing,apparel;sale

BOOK-03,Cookbook,35.99,books,kitchen
"""

TAX_CSV = """region,category,rate
US,*,0.05
US-CA,standard,0.0725
"""


def test_load_catalog():
    cat = load_catalog_csv(CATALOG_CSV, "USD")
    assert len(cat) == 3
    assert cat.get("MUG-01").tax_category == "standard"
    assert cat.get("TEE-02").tags == frozenset({"apparel", "sale"})


def test_catalog_errors_report_line():
    bad = "sku,name,price\nA,Apple,1.00\nB,Banana,oops\n"
    with pytest.raises(CatalogImportError) as info:
        load_catalog_csv(bad, "USD")
    assert info.value.line == 3
    with pytest.raises(CatalogImportError):
        load_catalog_csv("sku,name\nA,Apple\n", "USD")
    with pytest.raises(CatalogImportError) as info:
        load_catalog_csv("sku,name,price\nA,Apple,1\na,Again,2\n", "USD")
    assert "duplicate" in str(info.value)


def test_exporters():
    cat = load_catalog_csv(CATALOG_CSV, "USD")
    taxes = load_tax_csv(TAX_CSV)
    q = price([(cat.get("MUG-01"), 2)], [PercentOff("10")], taxes, "US-CA", "USD")
    assert available_exporters() == ["csv", "json"]
    text = export_quote(q, "csv")
    assert text.splitlines() == [
        "sku,quantity,unit_price,gross,discount,net,tax,total",
        "MUG-01,2,12.50,25.00,2.50,22.50,1.63,24.13",
        "TOTAL,2,,25.00,2.50,22.50,1.63,24.13",
    ]
    data = json.loads(export_quote(q, "json"))
    assert data["total"] == "24.13"
    assert data["discounts"] == [{"kind": "percent", "amount": "2.50"}]
    with pytest.raises(UnknownExporterError):
        export_quote(q, "xml")


@pytest.fixture
def files(tmp_path):
    cat = tmp_path / "catalog.csv"
    cat.write_text(CATALOG_CSV, encoding="utf-8")
    tax = tmp_path / "taxes.csv"
    tax.write_text(TAX_CSV, encoding="utf-8")
    return str(cat), str(tax)


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    code = main(argv, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def test_cli_quote(files):
    cat, tax = files
    code, out, _ = run([
        "quote", "--catalog", cat, "--taxes", tax, "--region", "US-CA",
        "--item", "mug-01=1", "--item", "MUG-01", "--item", "BOOK-03",
        "--discount", '{"kind": "fixed", "amount": "10", "currency": "USD"}',
        "--format", "json",
    ])
    assert code == 0
    data = json.loads(out)
    assert [line["sku"] for line in data["lines"]] == ["MUG-01", "BOOK-03"]
    assert data["discount_total"] == "10.00"


def test_cli_errors(files):
    cat, tax = files
    code, _, err = run(["quote", "--catalog", cat, "--taxes", tax, "--region", "US",
                        "--item", "NOPE"])
    assert code == 2
    assert "product not found" in err
    with pytest.raises(SystemExit):
        run(["quote", "--catalog", cat, "--taxes", tax, "--region", "US", "--item", "A=0"])
    with pytest.raises(SystemExit):
        run(["quote", "--catalog", cat, "--taxes", tax, "--region", "US", "--item", "A",
             "--discount", "{not json"])


def test_cli_lists_discounts():
    code, out, _ = run(["discounts"])
    assert code == 0
    assert out.split() == ["bxgy", "fixed", "percent"]
