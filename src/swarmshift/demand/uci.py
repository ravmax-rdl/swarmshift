"""Build the demand profile from UCI Online Retail II (Chen, 2012; CC BY 4.0).

Two years of a UK online retailer's invoice lines, 2009 to 2011. Kept: invoices that are
not cancellations (no leading C), quantity and price above 0, and stock codes that start
with five digits, which are products rather than postage, discounts or bank charges.
"""

from __future__ import annotations

import hashlib
import re
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from datetime import datetime
from pathlib import Path

from swarmshift.demand.profile import DemandProfile

UCI_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
UCI_PAGE = "https://archive.ics.uci.edu/dataset/502/online+retail+ii"
UCI_SHA256 = "572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb"
UCI_ZIP = Path("data/raw/uci/online_retail_ii.zip")
PROFILE = Path("data/demand/uci-online-retail-ii.json")

UciRow = tuple[str, str, int, datetime, float]  # invoice, stock code, quantity, time, price

PRODUCT = re.compile(r"^\d{5}")
MIN_BIN_SHARE = 0.005  # bins at either end of the day quieter than this are trimmed
TROLLEY_LINES = 20  # spec §5.3: the most lines one pick list holds


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_workbook(zip_path: Path) -> Iterator[UciRow]:
    """Every invoice line in the zipped workbook, both sheets, in file order."""
    from openpyxl import load_workbook

    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if n.endswith(".xlsx"))
        with z.open(name) as f:
            wb = load_workbook(f, read_only=True, data_only=True)
            for sheet in wb.worksheets:
                for values in sheet.iter_rows(min_row=2, max_col=6, values_only=True):
                    invoice, code, _, qty, when, price = values
                    if invoice is None:
                        continue
                    yield (str(invoice), str(code), int(qty), when, float(price))
            wb.close()


def build_profile(
    rows: Iterable[UciRow], top: int = 4000, source: dict[str, str] | None = None
) -> DemandProfile:
    lines: dict[str, set[str]] = defaultdict(set)  # invoice -> distinct product codes
    placed: dict[str, datetime] = {}
    read = kept_rows = 0
    for invoice, code, qty, when, price in rows:
        read += 1
        if invoice.startswith("C") or qty <= 0 or price <= 0 or not PRODUCT.match(code):
            continue
        kept_rows += 1
        lines[invoice].add(code)
        placed.setdefault(invoice, when)
    by_code = Counter(code for codes in lines.values() for code in codes)
    ranked = sorted(by_code.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
    sizes = Counter(len(codes) for codes in lines.values())
    bins = Counter((t.hour * 60 + t.minute) // 30 for t in placed.values())
    total = len(placed)
    busy = [b for b in sorted(bins) if bins[b] / total >= MIN_BIN_SHARE]
    first, last = busy[0], busy[-1]
    kept = sum(bins[b] for b in range(first, last + 1))
    over = sum(n for size, n in sizes.items() if size > TROLLEY_LINES)
    return DemandProfile(
        source={
            **(source or {}),
            "rows_read": str(read),
            "rows_kept": str(kept_rows),
            "intraday_from": f"{first // 2:02d}:{first % 2 * 30:02d}",
            "intraday_to": f"{(last + 1) // 2:02d}:{(last + 1) % 2 * 30:02d}",
        },
        skus=ranked,
        lines_per_order=dict(sorted(sizes.items())),
        intraday=[bins[b] / kept for b in range(first, last + 1)],
        orders=total,
        over_trolley_share=over / total,
    )


def uci_source(zip_path: Path) -> dict[str, str]:
    return {
        "dataset": "Online Retail II",
        "citation": "Chen, D. (2012). Online Retail II. UCI Machine Learning Repository.",
        "url": UCI_PAGE,
        "licence": "CC BY 4.0",
        "file": zip_path.name,
        "sha256": sha256(zip_path),
    }


def fetch(dest: Path = UCI_ZIP) -> str:
    """Download the UCI zip to `dest` unless a file with the pinned hash is already there.
    A download with any other hash is deleted and refused."""
    import urllib.request

    if dest.exists() and sha256(dest) == UCI_SHA256:
        return f"{dest} is already there"
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(UCI_URL, headers={"User-Agent": "swarmshift"})
    try:
        with urllib.request.urlopen(request, timeout=600) as response, open(part, "wb") as f:
            while block := response.read(1 << 20):
                f.write(block)
        got = sha256(part)
        if got != UCI_SHA256:
            raise ValueError(f"{UCI_URL} has sha256 {got}, not the pinned {UCI_SHA256}")
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)
    return f"downloaded {dest}"


def build(zip_path: Path = UCI_ZIP, out: Path = PROFILE) -> DemandProfile:
    if not zip_path.exists():
        raise FileNotFoundError(f"{zip_path} is missing: run `swarmshift data fetch` first")
    profile = build_profile(read_workbook(zip_path), source=uci_source(zip_path))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(profile.model_dump_json(indent=1) + "\n", encoding="utf-8")
    return profile
