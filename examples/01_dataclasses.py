"""Dataclasses in, JSON out, the same dataclasses back: dates, enums, decimals and nested objects included."""
import datetime as dt
import decimal
import enum
from dataclasses import dataclass, field
from typing import List, Optional

import smartjson


class Status(enum.Enum):
    PENDING = "pending"
    PAID = "paid"


@dataclass
class Line:
    sku: str
    quantity: int
    unit_price: decimal.Decimal


@dataclass
class Order:
    order_id: int
    status: Status
    created_at: dt.datetime
    lines: List[Line] = field(default_factory=list)
    note: Optional[str] = None


order = Order(1042, Status.PAID, dt.datetime(2026, 12, 2, 9, 30, tzinfo=dt.timezone.utc),
              [Line("KB-01", 2, decimal.Decimal("49.90"))])

text = smartjson.dumps(order, indent=2, naming="camel")   # orderId, createdAt, unitPrice...
print(text)

back = smartjson.loads(text, Order, naming="camel")
assert back == order
print(back.lines[0].unit_price * back.lines[0].quantity)  # Decimal('99.80'), not a float
