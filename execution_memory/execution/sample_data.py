"""Seeded sample orders and products, and the finance team's reference revenue."""

from __future__ import annotations

import random
from collections import defaultdict
from datetime import datetime, timedelta
from typing import NamedTuple

from execution_memory.constants import (
    BOUNDARY_ORDER_SHARE,
    CATEGORIES,
    MAX_ORDER_AMOUNT,
    MAX_PRODUCT_PRICE,
    MIN_ORDER_AMOUNT,
    MIN_PRODUCT_PRICE,
    REGIONS,
    SAMPLE_YEAR,
)

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
RevenueTable = dict[tuple[str, str], float]


class Order(NamedTuple):
    order_id: int
    customer_id: int
    region: str
    amount: float
    created_at: str  # UTC, as the source system stores it


class Product(NamedTuple):
    product_id: int
    sku: str
    category: str
    price: float
    updated_at: str


def _timestamp(rng: random.Random, utc_offset_hours: int) -> datetime:
    start = datetime(SAMPLE_YEAR, 1, 1)
    if rng.random() < BOUNDARY_ORDER_SHARE:
        # Early on the 1st in UTC is still the previous month in store time.
        month_start = datetime(SAMPLE_YEAR, rng.randint(2, 12), 1)
        return month_start + timedelta(seconds=rng.randint(0, abs(utc_offset_hours) * 3600 - 1))
    return start + timedelta(seconds=rng.randint(0, 364 * 24 * 3600))


def generate_orders(rows: int, seed: int, utc_offset_hours: int) -> list[Order]:
    rng = random.Random(seed)
    return [
        Order(
            order_id=i + 1,
            customer_id=rng.randint(1, max(rows // 20, 1)),
            region=rng.choice(REGIONS),
            amount=round(rng.uniform(MIN_ORDER_AMOUNT, MAX_ORDER_AMOUNT), 2),
            created_at=_timestamp(rng, utc_offset_hours).strftime(_TIME_FORMAT),
        )
        for i in range(rows)
    ]


def finance_revenue(orders: list[Order], utc_offset_hours: int) -> RevenueTable:
    """Monthly revenue by region in store time, as the finance report shows it."""
    totals: dict[tuple[str, str], float] = defaultdict(float)
    shift = timedelta(hours=utc_offset_hours)
    for order in orders:
        month = (datetime.strptime(order.created_at, _TIME_FORMAT) + shift).strftime("%Y-%m")
        totals[(month, order.region)] += order.amount
    return {key: round(value, 2) for key, value in totals.items()}


def generate_products(rows: int, seed: int) -> list[Product]:
    rng = random.Random(seed)
    start = datetime(SAMPLE_YEAR, 1, 1)
    return [
        Product(
            product_id=i + 1,
            sku=f"NS-{i + 1:07d}",
            category=rng.choice(CATEGORIES),
            price=round(rng.uniform(MIN_PRODUCT_PRICE, MAX_PRODUCT_PRICE), 2),
            updated_at=(start + timedelta(seconds=rng.randint(0, 364 * 24 * 3600))).strftime(_TIME_FORMAT),
        )
        for i in range(rows)
    ]
