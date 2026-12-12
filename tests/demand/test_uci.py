import zipfile
from datetime import datetime

import pytest

from swarmshift.demand.profile import DemandProfile, load_profile
from swarmshift.demand.uci import build_profile, read_workbook

DAY = datetime(2010, 12, 1)


def at(hh, mm):
    return DAY.replace(hour=hh, minute=mm)


def row(invoice, code, qty=1, when=None, price=1.0):
    return (invoice, code, qty, when or at(10, 0), price)


def test_cancellations_non_products_and_zero_quantities_are_dropped():
    rows = [
        row("489434", "85048"),
        row("C489449", "22087"),  # a cancellation
        row("489435", "POST"),  # postage, not a product
        row("489436", "M"),
        row("489437", "BANK CHARGES"),
        row("489438", "21232", qty=0),
        row("489439", "21232", price=0.0),
        row("489440", "2123"),  # four digits: not a product code
        row("489441", "84879A"),  # five digits and a letter: a product
    ]
    p = build_profile(rows)
    assert p.skus == [("84879A", 1), ("85048", 1)]
    assert p.orders == 2
    assert (p.source["rows_read"], p.source["rows_kept"]) == ("9", "2")


def test_ranks_count_invoice_lines_and_break_ties_by_code():
    rows = [row("1", "22222"), row("2", "22222"), row("3", "11111"), row("3", "33333")]
    rows += [row("4", "33333"), row("4", "33333", qty=3)]  # one code twice on an invoice
    assert build_profile(rows).skus == [("22222", 2), ("33333", 2), ("11111", 1)]
    assert build_profile(rows, top=1).skus == [("22222", 2)]


def test_lines_per_order_counts_distinct_codes_per_invoice():
    rows = [row("1", "11111"), row("1", "11111"), row("2", "11111"), row("2", "22222")]
    rows += [row("3", f"{10000 + i}") for i in range(21)]
    p = build_profile(rows)
    assert p.lines_per_order == {1: 1, 2: 1, 21: 1}
    assert p.over_trolley_share == pytest.approx(1 / 3)


def test_intraday_trims_quiet_bins_at_both_ends_and_sums_to_one():
    # 1 invoice at 07:10, 300 between 09:00 and 10:59, 1 at 19:40: the lone ones are under
    # 0.5% of 302, so the shape runs from the 09:00 bin to the 10:30 bin.
    rows = [row("E", "11111", when=at(7, 10)), row("L", "11111", when=at(19, 40))]
    for i in range(300):
        rows.append(row(f"I{i}", "11111", when=at(9 + i // 150, (i % 150) // 5 * 2)))
    p = build_profile(rows)
    assert len(p.intraday) == 4 and p.bin_min == 30
    assert sum(p.intraday) == pytest.approx(1)
    assert p.intraday == pytest.approx([0.25, 0.25, 0.25, 0.25])
    assert (p.source["intraday_from"], p.source["intraday_to"]) == ("09:00", "11:00")


def test_a_quiet_bin_inside_the_day_is_kept():
    rows = [row(f"A{i}", "11111", when=at(9, 0)) for i in range(100)]
    rows += [row(f"B{i}", "11111", when=at(10, 0)) for i in range(100)]
    assert build_profile(rows).intraday == pytest.approx([0.5, 0, 0.5])


def test_profile_round_trips(tmp_path):
    p = build_profile([row("1", "11111"), row("2", "22222", when=at(9, 0))])
    path = tmp_path / "p.json"
    path.write_text(p.model_dump_json(), encoding="utf-8")
    assert load_profile(path) == p
    with pytest.raises(ValueError, match="sum to 1"):
        DemandProfile.model_validate({**p.model_dump(), "intraday": [0.5, 0.2]})


def test_read_workbook_reads_both_sheets(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    header = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price"]
    first = wb.active
    first.title = "Year 2009-2010"
    first.append([*header, "Customer ID", "Country"])
    first.append([489434, 85048, "LIGHTS", 12, at(7, 45), 6.95, 13085, "United Kingdom"])
    second = wb.create_sheet("Year 2010-2011")
    second.append([*header, "Customer ID", "Country"])
    second.append(["C536379", "D", "Discount", -1, at(9, 41), 27.5, 14527, "United Kingdom"])
    second.append([536380, "22961", "JAM", 24, at(9, 41), 0.85, None, "United Kingdom"])
    xlsx = tmp_path / "online_retail_II.xlsx"
    wb.save(xlsx)
    zipped = tmp_path / "online_retail_ii.zip"
    with zipfile.ZipFile(zipped, "w") as z:
        z.write(xlsx, xlsx.name)
    assert list(read_workbook(zipped)) == [
        ("489434", "85048", 12, at(7, 45), 6.95),
        ("C536379", "D", -1, at(9, 41), 27.5),
        ("536380", "22961", 24, at(9, 41), 0.85),
    ]
