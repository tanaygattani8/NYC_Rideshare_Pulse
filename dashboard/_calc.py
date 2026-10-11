"""Small calculations the pages share. Self-check: .venv/Scripts/python.exe dashboard/_calc.py"""


def yoy(latest, prior):
    """Change vs the same month a year earlier; None while that month isn't in gold yet."""
    if prior is None or prior != prior or prior == 0:  # prior != prior is the NaN test
        return None
    return latest / prior - 1


def delta_text(change, versus, unit="%"):
    """KPI note: '▲ 4.1% vs Aug 2025', '▼ 1.2 pp vs Jan 2022', or why there is no comparison."""
    if change is None:
        return f"no {versus} data yet"
    size = f"{abs(change) * 100:.1f} pp" if unit == "pp" else f"{abs(change):.1%}"
    return f"{'▲' if change >= 0 else '▼'} {size} vs {versus}"


def compact(n):
    """14,751,591 -> '14.8M'; billions keep two decimals because the headline total lives there."""
    for size, suffix, places in ((1e9, "B", 2), (1e6, "M", 1), (1e3, "K", 1)):
        if abs(n) >= size:
            return f"{n / size:.{places}f}{suffix}"
    return f"{n:,.0f}"


def bucket_quantile(buckets, counts, q, width, top=None):
    """Upper edge of the bucket where the running share of trips reaches q.
    With 1-minute wait buckets that reads as 'a share q of riders waited under X minutes'.
    `top` is the open-ended last bucket ("30+ min"): it has no upper edge, so None."""
    total, running = sum(counts), 0
    for bucket, count in sorted(zip(buckets, counts)):
        running += count
        if running >= q * total:
            return None if bucket == top else bucket + width
    return None

if __name__ == "__main__":
    assert abs(yoy(110, 100) - 0.10) < 1e-12
    assert yoy(5, None) is None and yoy(5, 0) is None and yoy(5, float("nan")) is None  # month not loaded yet
    assert delta_text(None, "Aug 2025") == "no Aug 2025 data yet"
    assert delta_text(0.041, "Aug 2025") == "▲ 4.1% vs Aug 2025"
    assert delta_text(-0.0125, "Jan 2022", unit="pp") == "▼ 1.2 pp vs Jan 2022"
    assert compact(14_751_591) == "14.8M" and compact(634_600_000) == "634.6M"
    assert compact(1_070_000_000) == "1.07B" and compact(950) == "950"
    # 10 trips: 5 waited 0-1 min, 4 waited 1-2, 1 waited 2-3 -> half within 1 min, 90% within 2
    assert bucket_quantile([0, 1, 2], [5, 4, 1], 0.5, width=1) == 1
    assert bucket_quantile([0, 1, 2], [5, 4, 1], 0.9, width=1) == 2
    assert bucket_quantile([2, 0, 1], [1, 5, 4], 0.9, width=1) == 2  # input order doesn't matter
    # crossing in the open-ended top bucket ("30+ min"): there is no upper edge to report
    assert bucket_quantile([0, 30], [1, 9], 0.9, width=1, top=30) is None
    assert bucket_quantile([0, 29], [1, 9], 0.9, width=1, top=30) == 30  # 29-30 is a closed bucket
    print("ok")
