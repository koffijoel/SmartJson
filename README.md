# SmartJson

[![PyPI](https://img.shields.io/pypi/v/smartjson.svg)](https://pypi.org/project/smartjson/)
[![Python](https://img.shields.io/pypi/pyversions/smartjson.svg)](https://pypi.org/project/smartjson/)
[![Tests](https://github.com/koffijoel/SmartJson/actions/workflows/release.yml/badge.svg)](https://github.com/koffijoel/SmartJson/actions)
[![License](https://img.shields.io/pypi/l/smartjson.svg)](LICENSE)

**JSON for real Python objects.** Dump dataclasses, enums, dates, decimals, UUIDs and your own
classes, and load the JSON back into the same typed objects, guided by your type hints. Zero
dependencies, fully typed, Python 3.9+. [Français](README.fr.md)

```python
import smartjson

text = smartjson.dumps(order, indent=2, naming="camel")
order = smartjson.loads(text, Order, naming="camel")     # a real Order, with real dates and Decimals
```

## Install

```sh
pip install smartjson
```

## Why

`json.dumps` stops at the first `datetime`, and `json.loads` gives you nested dicts. SmartJson
fills that gap without asking you to change your classes:

- **Round trips**: what you dump comes back equal, nested dataclasses, `Optional`, `list[...]`
  and `dict[...]` included.
- **Precise errors**: `$.items[1].item_id: expected an integer, got a string 'two'`.
- **No magic base class**: plain dataclasses, NamedTuples, TypedDicts or ordinary classes.

## Dump

```python
from dataclasses import dataclass, field
import datetime as dt, decimal, enum
import smartjson

class Status(enum.Enum):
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
    lines: list[Line] = field(default_factory=list)

smartjson.dumps(order, indent=2, naming="camel")
```

```json
{
  "orderId": 1042,
  "status": "paid",
  "createdAt": "2026-12-02T09:30:00+00:00",
  "lines": [{ "sku": "KB-01", "quantity": 2, "unitPrice": "49.90" }]
}
```

Options:

| Option | Effect |
|---|---|
| `indent`, `sort_keys`, `ensure_ascii` | same as `json.dumps` |
| `naming` | field names: `"camel"`, `"pascal"`, `"snake"`, `"kebab"` or a function |
| `omit_none` | leave out fields whose value is `None` |
| `allow_nan` | accept `NaN` / `Infinity` (not valid JSON, refused by default) |
| `schema` | validate the produced data first |

`smartjson.to_data(obj)` returns the plain dicts and lists without making a string.

## Load

```python
order = smartjson.loads(text, Order, naming="camel")
users = smartjson.loads(text, list[User])
prices = smartjson.loads(text, dict[str, decimal.Decimal])
```

Without a type, objects become `JsonObject`: a real `dict` that you can also read with dots.

```python
config = smartjson.loads('{"server": {"host": "localhost"}, "x-debug": true}')
config.server.host        # 'localhost'
config["x-debug"]         # keys that are not identifiers stay reachable
```

Options:

| Option | Effect |
|---|---|
| `naming` | the convention used when the JSON was written |
| `extra="forbid"` | reject unknown fields (default: ignore them) |
| `strict=False` | accept `"42"` for an `int`, `"true"` for a `bool` |
| `schema` | validate the parsed data first |

Files: `smartjson.dump(obj, "out/data.json")` creates the folders and writes atomically, so a crash
never leaves half a file. `smartjson.load("data.json", Order)` reads it back. Both also accept open
file objects.

## Supported types

| Python | JSON | Loaded back as |
|---|---|---|
| dataclass, NamedTuple, TypedDict, plain class | object | the same class (from `__init__` and its annotations) |
| `datetime`, `date`, `time` | ISO 8601 string, timezone kept | the same type, `Z` accepted |
| `timedelta` | seconds (number) | `timedelta` |
| `Decimal` | string, no precision lost | `Decimal` |
| `UUID`, `Path` | string | `UUID`, `Path` |
| `Enum`, `IntEnum` | its value | the member (by value or name) |
| `bytes` | base64 string | `bytes` |
| `complex` | `{"real", "imag"}` | `complex` |
| `set`, `frozenset`, `tuple`, `deque` | array (sets sorted when possible) | the annotated container |
| `Optional`, `Union`, `Literal`, `Annotated` | as the value | the first member that fits |
| objects with `__json__()` or `to_json()` | whatever the method returns | |

Circular references raise `SmartJsonCircularDependencyError`; an object used twice is fine.

## Your own types and field options

```python
@smartjson.encoder(Money)
def money_to_json(m):
    return f"{m.amount} {m.currency}"

@smartjson.decoder(Money)
def money_from_json(text):
    amount, currency = text.split()
    return Money(Decimal(amount), currency)

@dataclass
class Account:
    owner: str
    balance: Money
    api_key: str = smartjson.field(exclude=True, default="")   # never written
    iban: str = smartjson.field(alias="IBAN", default="")      # custom JSON key
```

`smartjson.register(Money, encode=..., decode=...)` does the same without decorators.

## Validation

```python
smartjson.validate(data, Order)     # data must load as an Order
smartjson.validate(data, {          # or the SmartJson 2.x schema format
    "name": {"type": "str", "required": True},
    "tags": {"type": "list", "item_type": "str"},
    "address": {"type": "dict", "schema": {"city": {"type": "str", "required": True}}},
    "kind": {"enum": ["a", "b"]},
    "note": {"type": "str", "nullable": True},
})
```

Errors raise `SmartJsonSchemaValidationError`. Its `path` attribute points at the problem.

## Command line

```sh
smartjson format data.json --sort-keys        # pretty-print; -i rewrites the file, --compact for one line
smartjson validate *.json --schema schema.json
smartjson get data.json 'users[0].name' --raw
smartjson convert data.json --naming camel -o out.json
cat data.json | smartjson get - users[-1]
```

`python -m smartjson` works too.

## Errors

Every error is a `SmartJsonError`, with `message`, `path` (like `$.lines[0].sku`) and
`original_exception`. The subclasses are:

- `SmartJsonSerializationError`, `SmartJsonCircularDependencyError` and
  `SmartJsonUnsupportedTypeError` when dumping;
- `SmartJsonDeserializationError` when loading;
- `SmartJsonSchemaValidationError` when validating.

## Migrating from 2.x

The `SmartJson` class still works and shows a `DeprecationWarning`. Its output is unchanged, so
nothing breaks. The new functions fix what 2.x got wrong:

| 2.x (`SmartJson` class) | 3.0 (`dumps` / `loads`) |
|---|---|
| `None` written as `""` | `null` |
| objects wrapped in `{"ClassName": {...}}` | the object itself |
| dates come back as strings, except one exact format | real `datetime` / `date` / `time` |
| `toObject` returns an untyped `_KObject`; keys like `x-y` unreachable | your class, or a `JsonObject` (a dict) |
| needs `six`, claims Python 2.7 but does not run there | no dependency, Python 3.9+ |

```python
# 2.x
SmartJson(order).serialize(pretty=True)
SmartJson().toObject(text)
SmartJson(order).serializeToJsonFile("out", "order.json")
SmartJson().toObjectFromFile("out/order.json")

# 3.0
smartjson.dumps(order, indent=2)
smartjson.loads(text, Order)        # or loads(text) for a JsonObject
smartjson.dump(order, "out/order.json")
smartjson.load("out/order.json", Order)
```

`from smartjson.core import SmartJson` and the 2.x exception names keep working.

## Development

```sh
python -m unittest discover -s tests        # 64 tests
ruff check . && mypy smartjson              # lint, strict types
```

To release, bump `__version__` in `smartjson/__init__.py` and add a `CHANGELOG.md` section. CI tags
the version and publishes the GitHub release, then the PyPI package.

## Support

If SmartJson saves you time, you can support my work on [Patreon](https://www.patreon.com/koffijoel).

## License

[MIT](LICENSE), by [Koffi Joel](https://github.com/koffijoel).
