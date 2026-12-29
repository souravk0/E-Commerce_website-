from collections import Counter, defaultdict
from itertools import permutations
import numpy as np
from .forecast import forecast
from .models import Order, now


def segment(rows):
    x = np.array(rows, float)
    if len(x) < 3 or len(np.unique(x, axis=0)) < 3:
        return []
    z = (x - x.mean(0)) / np.maximum(x.std(0), 1e-9)
    centers = z[[0, len(x) // 2, -1]]
    for _ in range(40):
        labels = ((z[:, None] - centers) ** 2).sum(2).argmin(1)
        centers = np.array(
            [
                z[labels == j].mean(0) if any(labels == j) else c
                for j, c in enumerate(centers)
            ]
        )
    return [
        dict(
            customers=int(sum(labels == j)),
            rfm=x[labels == j].mean(0).round(1).tolist(),
        )
        for j in sorted(set(labels))
    ]


def report(source="paid"):
    users = defaultdict(list)
    counts, pairs, sales, status = Counter(), Counter(), Counter(), Counter()
    samples = []
    for o in (
        Order.objects.filter(status=source)
        .prefetch_related("lines__product")
        .order_by("created", "pk")
    ):
        users[o.user_id].append(o)
        status[o.status] += 1
        basket = set()
        for l in o.lines.all():
            basket.add(l.product.name)
            sales[l.product.category] += l.qty * l.price
        counts.update(basket)
        pairs.update(permutations(sorted(basket), 2))
    rows = []
    for orders in users.values():
        rows.append(
            [
                (now().date() - orders[-1].created.date()).days,
                len(orders),
                sum(o.total for o in orders),
            ]
        )
        for i, (prev, current) in enumerate(zip(orders, orders[1:])):
            if prev.created < current.created:
                samples.append(
                    [
                        current.created.timestamp(),
                        prev.total,
                        len(prev.lines.all()),
                        i + 1,
                        prev.created.weekday(),
                        current.total,
                    ]
                )
    n = sum(status.values())
    rules = [
        dict(
            pair=" → ".join([a, b]),
            support=round(k / n, 3),
            confidence=round(k / counts[a], 2),
            lift=round(k * n / counts[a] / counts[b], 2),
        )
        for (a, b), k in pairs.most_common()
        if k >= 3 and k * n > counts[a] * counts[b]
    ]
    return dict(
        orders=n,
        source=source,
        sales=sales,
        total=sum(sales.values()),
        segments=segment(rows),
        rules=rules[:5],
        ann=forecast(samples),
    )
