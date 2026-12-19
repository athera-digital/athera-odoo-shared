"""Depreciation engine shared by the commercial board and the fiscal schedule (PMK 72/2023).

Months are integers ``year * 12 + month - 1`` so that ranges are plain arithmetic.
"""

import calendar
from datetime import date

FISCAL_GROUPS = [
    ("g1", "Group 1 (4 years)"),
    ("g2", "Group 2 (8 years)"),
    ("g3", "Group 3 (16 years)"),
    ("g4", "Group 4 (20 years)"),
    ("building", "Permanent Building (20 years)"),
    ("building_np", "Non-permanent Building (10 years)"),
    ("none", "Not Depreciated for Tax"),
]
# Useful life in months per fiscal group (UU PPh Pasal 11 (6), PMK 72/2023).
FISCAL_MONTHS = {"g1": 48, "g2": 96, "g3": 192, "g4": 240, "building": 240, "building_np": 120, "none": 0}
BUILDINGS = ("building", "building_np")
METHODS = [("linear", "Straight Line"), ("degressive", "Declining Balance")]


def month_index(day):
    return day.year * 12 + day.month - 1


def month_end(index):
    year, month = divmod(index, 12)
    return date(year, month + 1, calendar.monthrange(year, month + 1)[1])


def month_start(index):
    year, month = divmod(index, 12)
    return date(year, month + 1, 1)


def fiscal_year(index, last_month):
    """Fiscal year (the calendar year it ends in) of a month, for a fiscal year ending in ``last_month`` (1-12)."""
    year, month = divmod(index, 12)
    return year + 1 if month + 1 > last_month else year


def annual_rate(method, months):
    rate = 12.0 / months
    return 2 * rate if method == "degressive" else rate


def schedule(first, last, value, method, months, last_fy_month, rounding):
    """Monthly amounts from month ``first`` to ``last`` (inclusive) that depreciate ``value`` to zero.

    ``months`` is the full useful life (gives the rate); ``rounding(amount)`` rounds to the currency.
    Straight line: equal parts over the remaining months. Declining balance: per fiscal year,
    rate x value at the start of that year (or at ``first``) x months in that year / 12, spread evenly;
    the last month always takes what is left ("disusutkan sekaligus"). Returns ``[(month, amount)]``.
    """
    if value <= 0 or last < first:
        return []
    result = []
    remaining = value
    if method == "linear":
        per_month = value / (last - first + 1)
        done = 0.0
        for count, index in enumerate(range(first, last), start=1):
            amount = rounding(per_month * count) - done
            done += amount
            result.append((index, amount))
        result.append((last, rounding(value - done)))
        return [row for row in result if row[1]]
    rate = annual_rate(method, months)
    index = first
    while index <= last:
        fy = fiscal_year(index, last_fy_month)
        year_months = [i for i in range(index, last + 1) if fiscal_year(i, last_fy_month) == fy]
        if year_months[-1] == last:
            year_amount = remaining
        else:
            year_amount = min(remaining, rate * remaining * len(year_months) / 12)
        done = 0.0
        for count, month in enumerate(year_months, start=1):
            if month == last:
                amount = rounding(remaining - done)
            else:
                amount = rounding(year_amount * count / len(year_months)) - done
            done += amount
            result.append((month, amount))
        remaining = rounding(remaining - done)
        index = year_months[-1] + 1
    return [row for row in result if row[1]]
