"""Tests of the 3.x API: dumps / loads / dump / load, typed decoding, registry, schema, CLI."""
import contextlib
import dataclasses
import datetime as dt
import decimal
import enum
import io
import json
import os
import shutil
import tempfile
import typing
import unittest
import uuid
from collections import OrderedDict, deque, namedtuple
from pathlib import Path, PurePosixPath
from typing import Dict, FrozenSet, List, Literal, NamedTuple, Optional, Set, Tuple, Union

import smartjson
from smartjson import JsonObject, SmartJsonError, cli


class Color(enum.Enum):
    RED = "red"
    BLUE = "blue"


class Level(enum.IntEnum):
    LOW = 1
    HIGH = 2


@dataclasses.dataclass
class Address:
    street_name: str
    city: str
    zip_code: Optional[str] = None


@dataclasses.dataclass
class User:
    user_id: int
    name: str
    email: Optional[str]
    addresses: List[Address] = dataclasses.field(default_factory=list)
    roles: Set[str] = dataclasses.field(default_factory=set)
    color: Color = Color.RED
    birthday: Optional[dt.date] = None
    password: str = smartjson.field(exclude=True, default="")
    display: str = smartjson.field(alias="displayName", default="")


class Point(NamedTuple):
    x: float
    y: float = 0.0


class Plain:
    def __init__(self, title: str, pages: int, when: dt.datetime, tags: Optional[List[str]] = None):
        self.title, self.pages, self.when, self.tags = title, pages, when, tags or []
        self._private = "hidden"

    def __eq__(self, other):
        return vars(self) == vars(other)


class Slotted:
    __slots__ = ("a", "b", "_c")

    def __init__(self, a, b=None):
        self.a = a
        if b is not None:
            self.b = b
        self._c = 3


class Movie(typing.TypedDict):
    title: str
    year: int


class Encode(unittest.TestCase):
    def data(self, obj, **kw):
        return json.loads(smartjson.dumps(obj, **kw))

    def test_scalars_and_none(self):
        data = {"a": None, "b": 1.5, "c": True, "d": "é"}
        self.assertEqual(self.data(data), data)
        self.assertIn("é", smartjson.dumps("é"))
        self.assertIn("\\u00e9", smartjson.dumps("é", ensure_ascii=True))

    def test_modern_types(self):
        u = uuid.uuid4()
        obj = {
            "dt": dt.datetime(2024, 1, 2, 3, 4, 5, 123456, tzinfo=dt.timezone.utc), "date": dt.date(2024, 1, 2),
            "time": dt.time(10, 30), "td": dt.timedelta(minutes=2), "dec": decimal.Decimal("1.10"), "uuid": u,
            "path": PurePosixPath("/tmp/x"), "bytes": b"\x00hi", "complex": 1 + 2j, "enum": Color.BLUE,
            "int_enum": Level.HIGH, "set": {3, 1, 2}, "frozen": frozenset({"b", "a"}), "tuple": (1, 2),
            "deque": deque([1]), "ordered": OrderedDict(b=1, a=2),
        }
        self.assertEqual(self.data(obj), {
            "dt": "2024-01-02T03:04:05.123456+00:00", "date": "2024-01-02", "time": "10:30:00", "td": 120.0,
            "dec": "1.10", "uuid": str(u), "path": "/tmp/x", "bytes": "AGhp", "complex": {"real": 1.0, "imag": 2.0},
            "enum": "blue", "int_enum": 2, "set": [1, 2, 3], "frozen": ["a", "b"], "tuple": [1, 2], "deque": [1],
            "ordered": {"b": 1, "a": 2},
        })

    def test_unsortable_set_keeps_items(self):
        self.assertEqual(sorted(self.data({1, "a"}), key=str), [1, "a"])

    def test_dict_keys(self):
        d = {1: "a", 2.5: "b", None: "d", Color.RED: "e", Level.LOW: "g", dt.date(2024, 1, 1): "f"}
        self.assertEqual(self.data(d), {"1": "g", "2.5": "b", "null": "d", "red": "e", "2024-01-01": "f"})
        self.assertEqual(self.data({True: 1, False: 0}), {"true": 1, "false": 0})
        with self.assertRaises(smartjson.SmartJsonUnsupportedTypeError):
            smartjson.dumps({(1, 2): "tuple key"})

    def test_dataclass_options(self):
        u = User(1, "Ada", None, [Address("Main St", "Paris")], {"admin"}, password="s3cret", display="ada")
        out = self.data(u, naming="camel")
        self.assertNotIn("password", out)
        self.assertEqual(out["displayName"], "ada")
        self.assertEqual(out["userId"], 1)
        self.assertEqual(out["addresses"][0], {"streetName": "Main St", "city": "Paris", "zipCode": None})
        self.assertNotIn("email", self.data(u, omit_none=True))
        self.assertEqual(self.data(Address("a", "b"), naming="kebab")["street-name"], "a")

    def test_objects(self):
        p = Plain("Book", 3, dt.datetime(2024, 1, 1))
        self.assertEqual(self.data(p), {"title": "Book", "pages": 3, "when": "2024-01-01T00:00:00", "tags": []})
        self.assertEqual(self.data(Slotted(1)), {"a": 1})
        self.assertEqual(self.data(Point(1, 2)), {"x": 1, "y": 2})
        self.assertEqual(self.data(namedtuple("P", "a b")(1, 2)), {"a": 1, "b": 2})

        class WithHook:
            def __json__(self):
                return {"hooked": True}
        self.assertEqual(self.data(WithHook()), {"hooked": True})

    def test_errors(self):
        a = {}
        a["self"] = a
        with self.assertRaises(smartjson.SmartJsonCircularDependencyError) as ctx:
            smartjson.dumps(a)
        self.assertEqual(ctx.exception.path, "$.self")
        with self.assertRaises(smartjson.SmartJsonSerializationError):
            smartjson.dumps(float("nan"))
        self.assertEqual(smartjson.dumps(float("inf"), allow_nan=True), "Infinity")
        with self.assertRaises(smartjson.SmartJsonUnsupportedTypeError):
            smartjson.dumps(object())
        with self.assertRaises(smartjson.SmartJsonUnsupportedTypeError):
            smartjson.dumps(int)
        shared = [1]
        self.assertEqual(self.data({"a": shared, "b": shared}), {"a": [1], "b": [1]})   # shared != circular

    def test_to_data(self):
        self.assertEqual(smartjson.to_data({"d": dt.date(2024, 1, 1)}), {"d": "2024-01-01"})


class Decode(unittest.TestCase):
    def test_untyped_gives_json_object(self):
        obj = smartjson.loads('{"name": "Ada", "x-y": 1, "items": [{"a": 1}], "n": null}')
        self.assertIsInstance(obj, JsonObject)
        self.assertEqual(obj.name, "Ada")
        self.assertEqual(obj["x-y"], 1)
        self.assertEqual(obj["items"][0].a, 1)
        self.assertTrue(callable(obj.items))           # dict methods win: use obj["items"] for that key
        self.assertIsNone(obj.n)
        obj.extra = 2
        self.assertEqual(obj["extra"], 2)
        del obj.extra
        with self.assertRaises(AttributeError):
            _ = obj.missing
        with self.assertRaises(AttributeError):
            del obj.missing
        self.assertIn("name", dir(obj))
        self.assertIn("JsonObject", repr(obj))
        self.assertEqual(json.loads(json.dumps(obj))["name"], "Ada")

    def test_dataclass_round_trip(self):
        u = User(1, "Ada", "a@x", [Address("Main St", "Paris", "75001")], {"admin", "dev"}, Color.BLUE,
                 dt.date(1815, 12, 10), display="ada")
        for naming in (None, "camel", "pascal", "snake", "kebab"):
            back = smartjson.loads(smartjson.dumps(u, naming=naming), User, naming=naming)
            self.assertEqual(back, dataclasses.replace(u, password=""), naming)

    def test_plain_class_namedtuple_typeddict(self):
        p = Plain("Book", 3, dt.datetime(2024, 1, 1, 12), ["a"])
        self.assertEqual(smartjson.loads(smartjson.dumps(p), Plain), p)
        self.assertEqual(smartjson.loads('{"x": 1}', Point), Point(1.0, 0.0))
        self.assertEqual(smartjson.loads("[1, 2]", Point), Point(1.0, 2.0))
        self.assertEqual(smartjson.loads('{"title": "A", "year": 1999}', Movie), {"title": "A", "year": 1999})
        with self.assertRaises(SmartJsonError):
            smartjson.loads('{"title": "A"}', Movie)
        with self.assertRaises(SmartJsonError):
            smartjson.loads('{}', Point)

        class Kw:
            def __init__(self, a: int, **rest):
                self.a, self.rest = a, rest
        k = smartjson.loads('{"a": 1, "b": {"c": 2}}', Kw)
        self.assertEqual((k.a, k.rest["b"].c), (1, 2))

    def test_generic_containers(self):
        self.assertEqual(smartjson.loads("[1, 2]", List[int]), [1, 2])
        self.assertEqual(smartjson.loads("[1, 2]", Tuple[int, ...]), (1, 2))
        self.assertEqual(smartjson.loads('[1, "a"]', Tuple[int, str]), (1, "a"))
        self.assertEqual(smartjson.loads("[1, 1]", Set[int]), {1})
        self.assertEqual(smartjson.loads("[1]", FrozenSet[int]), frozenset({1}))
        self.assertEqual(smartjson.loads("[1]", typing.Deque[int]), deque([1]))
        self.assertEqual(smartjson.loads('{"1": 2.5}', Dict[int, float]), {1: 2.5})
        self.assertEqual(smartjson.loads('{"a": [1]}', Dict[str, List[int]]), {"a": [1]})
        self.assertEqual(smartjson.loads('{"red": 1}', Dict[Color, int]), {Color.RED: 1})
        self.assertEqual(smartjson.loads("[1]", list), [1])
        self.assertEqual(smartjson.loads("[1]", tuple), (1,))
        self.assertEqual(smartjson.loads("[]", Tuple[()]), ())
        with self.assertRaises(SmartJsonError):
            smartjson.loads("[1, 2, 3]", Tuple[int, int])
        with self.assertRaises(SmartJsonError):
            smartjson.loads('{"x": 1}', Dict[int, int])
        with self.assertRaises(SmartJsonError):
            smartjson.loads('"x"', List[int])

    def test_unions_literals_optional(self):
        self.assertIsNone(smartjson.loads("null", Optional[int]))
        self.assertEqual(smartjson.loads("3", Union[float, int]), 3)
        self.assertIsInstance(smartjson.loads("3", Union[float, int]), int)
        self.assertIs(smartjson.loads("true", Union[int, bool]), True)
        self.assertEqual(smartjson.loads('"a"', Union[int, str]), "a")
        self.assertEqual(smartjson.loads('"b"', Literal["a", "b"]), "b")
        with self.assertRaises(SmartJsonError):
            smartjson.loads('"c"', Literal["a", "b"])
        with self.assertRaises(SmartJsonError):
            smartjson.loads("[1]", Union[int, str])
        self.assertEqual(smartjson.loads("1", typing.Annotated[int, "meta"]), 1)

    def test_scalars_strict_and_loose(self):
        self.assertEqual(smartjson.loads("2.0", int), 2)
        self.assertEqual(smartjson.loads("2", float), 2.0)
        for text, tp in (('"1"', int), ("true", int), ('"x"', float), ("1", str), ('"true"', bool), ("1", bool)):
            with self.assertRaises(SmartJsonError, msg=(text, tp)):
                smartjson.loads(text, tp)
        self.assertEqual(smartjson.loads('"42"', int, strict=False), 42)
        self.assertEqual(smartjson.loads('" 1.5 "', float, strict=False), 1.5)
        self.assertEqual(smartjson.loads("7", str, strict=False), "7")
        self.assertIs(smartjson.loads('"TRUE"', bool, strict=False), True)
        with self.assertRaises(SmartJsonError):
            smartjson.loads('"abc"', int, strict=False)
        self.assertIsNone(smartjson.loads("null", type(None)))
        with self.assertRaises(SmartJsonError):
            smartjson.loads("1", type(None))

    def test_modern_types(self):
        self.assertEqual(smartjson.loads('"2024-01-02T03:04:05Z"', dt.datetime),
                         dt.datetime(2024, 1, 2, 3, 4, 5, tzinfo=dt.timezone.utc))
        self.assertEqual(smartjson.loads('"2024-01-02 03:04:05.5"', dt.datetime),
                         dt.datetime(2024, 1, 2, 3, 4, 5, 500000))
        self.assertEqual(smartjson.loads('"2024-01-02T10:00:00"', dt.date), dt.date(2024, 1, 2))
        self.assertEqual(smartjson.loads('"10:30"', dt.time), dt.time(10, 30))
        self.assertEqual(smartjson.loads("90", dt.timedelta), dt.timedelta(seconds=90))
        self.assertEqual(smartjson.loads('"1.10"', decimal.Decimal), decimal.Decimal("1.10"))
        self.assertEqual(smartjson.loads("1.5", decimal.Decimal), decimal.Decimal("1.5"))
        u = uuid.uuid4()
        self.assertEqual(smartjson.loads(json.dumps(str(u)), uuid.UUID), u)
        self.assertEqual(smartjson.loads('"/a/b"', Path), Path("/a/b"))
        self.assertEqual(smartjson.loads('"AGhp"', bytes), b"\x00hi")
        self.assertEqual(smartjson.loads('{"real": 1, "imag": 2}', complex), 1 + 2j)
        self.assertEqual(smartjson.loads("[1, 2]", complex), 1 + 2j)
        self.assertEqual(smartjson.loads('"blue"', Color), Color.BLUE)
        self.assertEqual(smartjson.loads('"BLUE"', Color), Color.BLUE)      # by name too
        self.assertEqual(smartjson.loads("2", Level), Level.HIGH)
        bad = [('"2024-13-45"', dt.datetime), ('"x"', decimal.Decimal), ('"x"', uuid.UUID), ('"@@"', bytes),
               ('"green"', Color), ('"x"', dt.timedelta), ("true", decimal.Decimal), ('"x"', complex)]
        for text, tp in bad:
            with self.assertRaises(SmartJsonError, msg=(text, tp)):
                smartjson.loads(text, tp)

    def test_errors_have_paths(self):
        with self.assertRaises(SmartJsonError) as ctx:
            smartjson.loads('{"user_id": 1, "name": "A", "email": null, '
                            '"addresses": [{"street_name": 3, "city": "P"}]}', User)
        self.assertEqual(ctx.exception.path, "$.addresses[0].street_name")
        self.assertIn("expected a string", str(ctx.exception))
        with self.assertRaises(SmartJsonError) as ctx:
            smartjson.loads('{"name": "A"}', User)
        self.assertIn("user_id", str(ctx.exception))
        with self.assertRaises(SmartJsonError):
            smartjson.loads('{"user_id": 1, "name": "A", "email": null, "zzz": 1}', User, extra="forbid")
        with self.assertRaises(ValueError):
            smartjson.loads("{}", User, extra="maybe")
        with self.assertRaises(SmartJsonError):
            smartjson.loads("{bad json", User)
        with self.assertRaises(SmartJsonError):
            smartjson.loads(b"\xff\xfe", User)
        with self.assertRaises(SmartJsonError):
            smartjson.loads(123)

    def test_post_init_failures_and_non_init_fields(self):
        @dataclasses.dataclass
        class Positive:
            n: int
            doubled: int = dataclasses.field(init=False, default=0)

            def __post_init__(self):
                if self.n < 0:
                    raise ValueError("negative")
        with self.assertRaises(SmartJsonError) as ctx:
            smartjson.loads('{"n": -1}', Positive)
        self.assertIsInstance(ctx.exception.original_exception, ValueError)
        self.assertEqual(smartjson.loads('{"n": 2, "doubled": 4}', Positive).doubled, 4)

    def test_bytes_input_and_bom(self):
        self.assertEqual(smartjson.loads('﻿{"a": 1}'.encode()).a, 1)


class Registry(unittest.TestCase):
    def tearDown(self):
        smartjson.unregister(Money)

    def test_encoder_decoder(self):
        @smartjson.encoder(Money)
        def _enc(m):
            return f"{m.amount} {m.currency}"

        @smartjson.decoder(Money)
        def _dec(text):
            amount, currency = text.split()
            return Money(decimal.Decimal(amount), currency)
        self.assertEqual(smartjson.dumps({"p": Money(decimal.Decimal("9.5"), "EUR")}), '{"p": "9.5 EUR"}')
        self.assertEqual(smartjson.loads('"9.5 EUR"', Money), Money(decimal.Decimal("9.5"), "EUR"))
        self.assertEqual(smartjson.loads('{"price": "1 USD"}', Priced).price.currency, "USD")
        with self.assertRaises(SmartJsonError):
            smartjson.loads('"broken"', Money)

    def test_register_and_failing_encoder(self):
        smartjson.register(Money, encode=lambda m: 1 / 0)
        with self.assertRaises(smartjson.SmartJsonSerializationError):
            smartjson.dumps(Money(decimal.Decimal(1), "X"))
        smartjson.register(Money, decode=lambda d: Money(decimal.Decimal(d), "EUR"))
        self.assertEqual(smartjson.loads("2", Money).currency, "EUR")

    def test_naming(self):
        N = smartjson.Naming
        self.assertEqual(N.camel("user_id_v2"), "userIdV2")
        self.assertEqual(N.snake("userIDNumber"), "user_id_number")
        self.assertEqual(N.pascal("http_server"), "HttpServer")
        self.assertEqual(N.kebab("HTTPServer"), "http-server")
        self.assertEqual(smartjson.dumps(Address("a", "b"), naming=str.upper)[:15], '{"STREET_NAME":')
        with self.assertRaises(ValueError):
            smartjson.dumps({}, naming="yelling")


@dataclasses.dataclass(frozen=True)
class Money:
    amount: decimal.Decimal
    currency: str


@dataclasses.dataclass
class Priced:
    price: Money


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_dump_load_paths_and_files(self):
        path = os.path.join(self.tmp, "sub", "user.json")
        smartjson.dump(Address("a", "b"), path)
        self.assertEqual(smartjson.load(path, Address), Address("a", "b"))
        self.assertEqual(smartjson.load(Path(path)).city, "b")
        buf = io.StringIO()
        smartjson.dump([1], buf, indent=None)
        self.assertEqual(buf.getvalue(), "[1]\n")
        self.assertEqual(smartjson.load(io.StringIO("[1]")), [1])
        self.assertEqual(os.listdir(os.path.dirname(path)), ["user.json"])   # no temp file left

    def test_errors(self):
        with self.assertRaises(smartjson.SmartJsonDeserializationError):
            smartjson.load(os.path.join(self.tmp, "missing.json"))
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w") as fh:
            fh.write("{oops")
        with self.assertRaises(SmartJsonError) as ctx:
            smartjson.load(bad)
        self.assertIn("bad.json", str(ctx.exception))
        with self.assertRaises(smartjson.SmartJsonSerializationError):
            smartjson.dump({}, os.path.join(bad, "x.json"))                  # parent is a file
        with self.assertRaises(SmartJsonError):
            smartjson.load(self.tmp)                                       # a directory


class Schema(unittest.TestCase):
    SCHEMA = {"name": {"type": "str", "required": True}, "age": {"type": int},
              "tags": {"type": list, "item_type": "str"}, "kind": {"enum": ["a", "b"]},
              "address": {"type": "dict", "schema": {"city": {"type": str, "required": True}}},
              "items": {"type": "list", "item_schema": {"id": {"type": "int", "required": True}}},
              "note": {"type": "str", "nullable": True}, "score": {"type": float}}

    def test_valid(self):
        smartjson.validate({"name": "a", "age": 3, "tags": ["x"], "kind": "a", "address": {"city": "P"},
                            "items": [{"id": 1}], "note": None, "score": 3}, self.SCHEMA)
        smartjson.validate('{"name": "a"}', self.SCHEMA)
        smartjson.validate({"street_name": "a", "city": "b"}, Address)

    def test_invalid(self):
        cases = [({}, "$"), ({"name": 1}, "$.name"), ({"name": "a", "age": True}, "$.age"),
                 ({"name": "a", "tags": [1]}, "$.tags[0]"), ({"name": "a", "kind": "z"}, "$.kind"),
                 ({"name": "a", "address": {}}, "$.address"), ({"name": "a", "items": [{}]}, "$.items[0]"),
                 ({"name": "a", "tags": "x"}, "$.tags"), ("[1]", "$")]
        for data, path in cases:
            with self.assertRaises(smartjson.SmartJsonSchemaValidationError, msg=data) as ctx:
                smartjson.validate(data, self.SCHEMA)
            self.assertEqual(ctx.exception.path, path, data)
        with self.assertRaises(smartjson.SmartJsonSchemaValidationError):
            smartjson.validate({"city": "b"}, Address)
        for bad_schema in ({"a": "str"}, {"a": {"type": "decimal"}}, {"a": {"type": 3}}):
            with self.assertRaises(smartjson.SmartJsonSchemaValidationError):
                smartjson.validate({"a": 1}, bad_schema)

    def test_schema_option_of_dumps_and_loads(self):
        with self.assertRaises(smartjson.SmartJsonSchemaValidationError):
            smartjson.dumps({"name": 1}, schema=self.SCHEMA)
        with self.assertRaises(smartjson.SmartJsonSchemaValidationError):
            smartjson.loads('{"age": 1}', schema=self.SCHEMA)
        self.assertEqual(smartjson.loads('{"name": "a"}', schema=self.SCHEMA).name, "a")


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.file = os.path.join(self.tmp, "data.json")
        with open(self.file, "w") as fh:
            json.dump({"users": [{"user_name": "ada", "age": 36}], "ok": True}, fh)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_format_and_in_place(self):
        code, out, _ = self.run_cli("format", self.file, "--sort-keys")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith('{\n  "ok": true'))
        self.assertEqual(self.run_cli("format", self.file, "--compact")[1].count("\n"), 1)
        self.run_cli("format", "-i", self.file, "--indent", "4")
        with open(self.file) as fh:
            self.assertIn('    "users"', fh.read())

    def test_get(self):
        self.assertEqual(self.run_cli("get", self.file, "users[0].user_name")[1], '"ada"\n')
        self.assertEqual(self.run_cli("get", self.file, "$.users[-1].user_name", "--raw")[1], "ada\n")
        self.assertEqual(self.run_cli("get", self.file, "ok")[1], "true\n")
        for bad in ("users[5]", "nope", "ok[0]", "users.x", "users[0]]"):
            code, _, err = self.run_cli("get", self.file, bad)
            self.assertEqual(code, 2, bad)
            self.assertIn("smartjson:", err)

    def test_validate(self):
        schema = os.path.join(self.tmp, "schema.json")
        with open(schema, "w") as fh:
            json.dump({"ok": {"type": "bool", "required": True}, "users": {"type": "list"}}, fh)
        self.assertEqual(self.run_cli("validate", self.file, "--schema", schema)[0], 0)
        with open(schema, "w") as fh:
            json.dump({"missing": {"required": True}}, fh)
        code, out, _ = self.run_cli("validate", self.file, "--schema", schema)
        self.assertEqual(code, 1)
        self.assertIn("invalid", out)
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w") as fh:
            fh.write("{")
        self.assertEqual(self.run_cli("validate", bad, self.file)[0], 1)
        self.assertEqual(self.run_cli("format", os.path.join(self.tmp, "none.json"))[0], 2)

    def test_convert(self):
        code, out, _ = self.run_cli("convert", self.file, "--naming", "camel")
        self.assertIn('"userName"', out)
        target = os.path.join(self.tmp, "out.json")
        self.run_cli("convert", self.file, "--naming", "kebab", "-o", target, "--compact")
        with open(target) as fh:
            self.assertIn('"user-name"', fh.read())

    def test_stdin(self):
        import sys
        old = sys.stdin
        sys.stdin = io.TextIOWrapper(io.BytesIO(b'{"a": [1, 2]}'))
        try:
            self.assertEqual(self.run_cli("get", "-", "a[1]")[1], "2\n")
        finally:
            sys.stdin = old


class Legacy(unittest.TestCase):
    def test_still_importable_and_warns(self):
        from smartjson.core import SmartJson as Old
        self.assertIs(Old, smartjson.SmartJson)
        with self.assertWarns(DeprecationWarning):
            text = smartjson.SmartJson({"a": None}).serialize(pretty=False)
        self.assertEqual(json.loads(text), {"a": ""})        # 2.x behaviour kept on purpose

    def test_error_str(self):
        e = SmartJsonError("boom", original_exception=ValueError("x"), path="$.a")
        self.assertEqual(str(e), "$.a: boom (Caused by: ValueError - x)")
        self.assertEqual(str(SmartJsonError("$.a: already")), "$.a: already")


if __name__ == "__main__":
    unittest.main()
