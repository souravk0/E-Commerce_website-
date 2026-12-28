"""Read UCI Online Retail II offline. Emit aggregate JSON only."""

from collections import Counter, defaultdict
from datetime import timezone, datetime
from decimal import Decimal
from io import BytesIO
import json
import sys
from zipfile import ZipFile

from openpyxl import load_workbook
from store.forecast import forecast


def analyze(rows):
    counts = Counter()
    orders = {}
    for sheet_index, row in rows:
        invoice, sku, _, qty, date, price, customer, country = row
        counts["rows"] += 1
        # The two annual sheets overlap in December 2010.
        if sheet_index == 0 and date and date >= datetime(2010, 12, 1):
            counts["overlap_rows"] += 1
            continue
        if str(invoice).upper().startswith("C"):
            counts["cancellation_rows"] += 1
            continue
        if not customer or not invoice or not date or not sku:
            counts["missing_key_rows"] += 1
            continue
        if not qty or qty < 0 or not price or price < 0:
            counts["nonpositive_rows"] += 1
            continue
        key = (customer, invoice)
        if key not in orders:
            orders[key] = [date, Decimal(0), set()]
        order = orders[key]
        order[1] += Decimal(str(price)) * qty
        order[2].add(sku)
        counts["accepted_rows"] += 1

    histories = defaultdict(list)
    for (customer, invoice), (date, total, skus) in orders.items():
        histories[customer].append((date, str(invoice), float(total), len(skus)))
    samples = []
    for history in histories.values():
        history.sort()
        for i, (prev, target) in enumerate(zip(history, history[1:])):
            if target[0] == prev[0]:
                continue
            samples.append(
                [
                    target[0].replace(tzinfo=timezone.utc).timestamp(),
                    prev[2],
                    prev[3],
                    i + 1,
                    prev[0].weekday(),
                    target[2],
                ]
            )
    model = forecast(samples)
    if model:
        model["first_test_time"] = datetime.fromtimestamp(
            model.pop("cutoff"), timezone.utc
        ).isoformat()[:19]
    return dict(
        source="Chen, D. (2012), Online Retail II, UCI, CC BY 4.0",
        doi="https://doi.org/10.24432/C5CG6D",
        currency="GBP",
        counts=counts,
        invoices=len(orders),
        pairs=len(samples),
        ann=model,
    )


if __name__ == "__main__":
    with ZipFile(sys.argv[1]) as archive:
        workbook = load_workbook(
            BytesIO(archive.read("online_retail_II.xlsx")),
            read_only=True,
            data_only=True,
        )
        rows = (
            (index, r)
            for index, sheet in enumerate(workbook)
            for r in sheet.iter_rows(min_row=2, max_col=8, values_only=True)
        )
        print(json.dumps(analyze(rows), indent=2))
        workbook.close()
