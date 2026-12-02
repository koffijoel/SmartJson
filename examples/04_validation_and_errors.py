"""Clear errors with the exact path of the problem, and schema validation."""
from dataclasses import dataclass
from typing import List

import smartjson


@dataclass
class Item:
    item_id: int
    price: float


@dataclass
class Cart:
    owner: str
    items: List[Item]


try:
    smartjson.loads('{"owner": "Ada", "items": [{"item_id": 1, "price": 9.5}, {"item_id": "two", "price": 3}]}', Cart)
except smartjson.SmartJsonError as exc:
    print(exc)          # $.items[1].item_id: expected an integer, got a string 'two'

schema = {"owner": {"type": "str", "required": True}, "items": {"type": "list", "item_type": "dict"}}
smartjson.validate('{"owner": "Ada", "items": []}', schema)
print("valid")
