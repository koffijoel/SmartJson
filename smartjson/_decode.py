"""JSON data -> typed Python objects, guided by type hints."""
from __future__ import annotations

import base64
import binascii
import collections.abc as cabc
import dataclasses
import datetime as dt
import decimal
import enum
import inspect
import sys
import typing
import uuid
from collections import deque
from pathlib import Path, PurePath
from typing import Any, Callable, Optional, Union

from ._errors import SmartJsonDeserializationError
from ._jsonobject import wrap
from ._registry import NamingArg, field_options, find_decoder, naming_function

__all__ = ["from_data", "Decoder"]

_NONE = type(None)
try:                                    # Python 3.10+: X | Y unions
    from types import UnionType as _UnionType
except ImportError:                     # pragma: no cover - Python 3.9
    _UnionType = Union  # type: ignore[assignment,misc]

_ORIGIN_LIST = (list, cabc.Sequence, cabc.MutableSequence, cabc.Iterable, cabc.Collection)
_ORIGIN_SET = (set, frozenset, cabc.Set, cabc.MutableSet)
_ORIGIN_DICT = (dict, cabc.Mapping, cabc.MutableMapping)


class Decoder:
    """Options:

    - ``naming``: the convention used when the JSON was written (``"camel"``…) for field names;
    - ``extra``: ``"ignore"`` (default) or ``"forbid"`` unknown keys of dataclasses and objects;
    - ``strict``: when False, numbers in strings ("42") and the like are converted instead of refused.
    """

    def __init__(self, *, naming: NamingArg = None, extra: str = "ignore", strict: bool = True) -> None:
        if extra not in ("ignore", "forbid"):
            raise ValueError("extra must be 'ignore' or 'forbid'")
        self.rename: Optional[Callable[[str], str]] = naming_function(naming)
        self.extra = extra
        self.strict = strict

    def fail(self, path: str, message: str, exc: Optional[BaseException] = None) -> SmartJsonDeserializationError:
        return SmartJsonDeserializationError(message, original_exception=exc, path=path)

    # ------------------------------------------------------------------ dispatch
    def decode(self, data: Any, tp: Any, path: str = "$") -> Any:
        if tp is Any or tp is object:
            return wrap(data)
        custom = find_decoder(tp)
        if custom is not None:
            try:
                return custom(data)
            except Exception as exc:
                raise self.fail(path, f"custom decoder for {tp.__name__} failed", exc) from exc
        origin = typing.get_origin(tp)
        args = typing.get_args(tp)
        if origin is Union or origin is _UnionType:
            return self._union(data, args, path)
        if origin is typing.Literal:
            if data in args:
                return data
            raise self.fail(path, f"expected one of {list(args)!r}, got {data!r}")
        if _is_annotated(tp):
            return self.decode(data, args[0], path)
        if origin is not None:
            return self._generic(data, origin, args, path)
        if tp is None or tp is _NONE:
            if data is None:
                return None
            raise self.fail(path, f"expected null, got {_kind(data)}")
        if isinstance(tp, typing.TypeVar):
            return wrap(data)
        if isinstance(tp, type):
            return self._class(data, tp, path)
        if isinstance(tp, str):
            raise self.fail(path, f"unresolved forward reference {tp!r}")
        raise self.fail(path, f"unsupported type annotation {tp!r}")

    def _union(self, data: Any, args: tuple, path: str) -> Any:  # type: ignore[type-arg]
        if data is None and _NONE in args:
            return None
        errors = []
        ordered = sorted((a for a in args if a is not _NONE), key=_union_rank(data))
        for arg in ordered:
            try:
                return self.decode(data, arg, path)
            except SmartJsonDeserializationError as exc:
                errors.append(exc.message)
        names = " | ".join(_name(a) for a in args)
        raise self.fail(path, f"value {_short(data)} does not fit {names} ({'; '.join(errors)})")

    def _generic(self, data: Any, origin: Any, args: tuple, path: str) -> Any:  # type: ignore[type-arg]
        if origin is tuple:
            seq = self._expect(data, list, path)
            if len(args) == 2 and args[1] is Ellipsis:
                return tuple(self.decode(v, args[0], f"{path}[{i}]") for i, v in enumerate(seq))
            if args == ((),):
                args = ()
            if args and len(seq) != len(args):
                raise self.fail(path, f"expected {len(args)} items, got {len(seq)}")
            types = args or (Any,) * len(seq)
            return tuple(self.decode(v, a, f"{path}[{i}]") for i, (v, a) in enumerate(zip(seq, types)))
        item = args[0] if args else Any
        if origin in _ORIGIN_SET:
            out = {self.decode(v, item, f"{path}[{i}]") for i, v in enumerate(self._expect(data, list, path))}
            return frozenset(out) if origin is frozenset else out
        if origin is deque:
            return deque(self.decode(v, item, f"{path}[{i}]") for i, v in enumerate(self._expect(data, list, path)))
        if origin in _ORIGIN_LIST:
            return [self.decode(v, item, f"{path}[{i}]") for i, v in enumerate(self._expect(data, list, path))]
        if origin in _ORIGIN_DICT or (isinstance(origin, type) and issubclass(origin, dict)):
            kt, vt = (args + (Any, Any))[:2] if args else (Any, Any)
            obj = self._expect(data, dict, path)
            return {self._key(k, kt, path): self.decode(v, vt, f"{path}.{k}") for k, v in obj.items()}
        if origin is type:
            raise self.fail(path, "cannot load a class from JSON")
        return self.decode(data, origin, path)

    # ------------------------------------------------------------------ classes
    def _class(self, data: Any, cls: type, path: str) -> Any:
        if cls is bool:
            if isinstance(data, bool):
                return data
            if not self.strict and isinstance(data, str) and data.lower() in ("true", "false"):
                return data.lower() == "true"
            raise self.fail(path, f"expected a boolean, got {_kind(data)}")
        if cls is int:
            if isinstance(data, int) and not isinstance(data, bool):
                return data
            if isinstance(data, float) and data.is_integer():
                return int(data)
            return self._loose(data, int, path, "an integer")
        if cls is float:
            if isinstance(data, (int, float)) and not isinstance(data, bool):
                return float(data)
            return self._loose(data, float, path, "a number")
        if cls is str:
            if isinstance(data, str):
                return data
            if not self.strict and isinstance(data, (int, float)) and not isinstance(data, bool):
                return str(data)
            raise self.fail(path, f"expected a string, got {_kind(data)}")
        if issubclass(cls, enum.Enum):
            return self._enum(data, cls, path)
        if cls in (dt.datetime, dt.date, dt.time):
            return self._datetime(data, cls, path)
        if cls is dt.timedelta:
            if isinstance(data, (int, float)) and not isinstance(data, bool):
                return dt.timedelta(seconds=data)
            raise self.fail(path, f"expected a number of seconds, got {_kind(data)}")
        if cls is decimal.Decimal:
            if isinstance(data, (str, int, float)) and not isinstance(data, bool):
                try:
                    return decimal.Decimal(str(data))
                except decimal.InvalidOperation as exc:
                    raise self.fail(path, f"invalid decimal {data!r}", exc) from exc
            raise self.fail(path, f"expected a decimal, got {_kind(data)}")
        if cls is uuid.UUID:
            try:
                return uuid.UUID(self._expect(data, str, path))
            except ValueError as exc:
                raise self.fail(path, f"invalid UUID {data!r}", exc) from exc
        if issubclass(cls, PurePath):
            return (Path if cls is PurePath else cls)(self._expect(data, str, path))
        if cls in (bytes, bytearray):
            try:
                return cls(base64.b64decode(self._expect(data, str, path), validate=True))
            except (binascii.Error, ValueError) as exc:
                raise self.fail(path, "invalid base64 data", exc) from exc
        if cls is complex:
            if isinstance(data, dict) and {"real", "imag"} <= data.keys():
                return complex(data["real"], data["imag"])
            if isinstance(data, list) and len(data) == 2:
                return complex(*data)
            raise self.fail(path, f"expected {{real, imag}}, got {_kind(data)}")
        if cls in (list, tuple, set, frozenset, dict, deque):
            return self._generic(data, cls, (), path)
        if dataclasses.is_dataclass(cls):
            return self._dataclass(data, cls, path)
        if issubclass(cls, tuple) and hasattr(cls, "_fields"):
            return self._namedtuple(data, cls, path)
        if _is_typeddict(cls):
            return self._typeddict(data, cls, path)
        return self._object(data, cls, path)

    def _loose(self, data: Any, cls: type, path: str, what: str) -> Any:
        if not self.strict and isinstance(data, str):
            try:
                return cls(data.strip())
            except ValueError:
                pass
        raise self.fail(path, f"expected {what}, got {_kind(data)}")

    def _enum(self, data: Any, cls: type[enum.Enum], path: str) -> Any:
        try:
            return cls(data)
        except ValueError:
            if isinstance(data, str) and data in cls.__members__:
                return cls[data]
        values = ", ".join(repr(m.value) for m in cls)
        raise self.fail(path, f"{_short(data)} is not a {cls.__name__} (expected one of {values})")

    def _datetime(self, data: Any, cls: type, path: str) -> Any:
        text = self._expect(data, str, path).strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            if cls is dt.date:
                return dt.date.fromisoformat(text[:10]) if len(text) >= 10 and text[10:11] in ("", "T", " ") \
                    else dt.date.fromisoformat(text)
            if cls is dt.time:
                return dt.time.fromisoformat(text)
            if sys.version_info < (3, 11) and "." in text:           # 3.9/3.10 need 3 or 6 fraction digits
                text = _pad_fraction(text)
            return dt.datetime.fromisoformat(text)
        except ValueError as exc:
            raise self.fail(path, f"invalid ISO 8601 {cls.__name__} {data!r}", exc) from exc

    def _fields_of(self, cls: type, path: str) -> dict:  # type: ignore[type-arg]
        try:
            return typing.get_type_hints(cls)
        except Exception as exc:  # noqa: BLE001 - unresolved forward references, X | Y on 3.9...
            raise self.fail(path, f"cannot read the type hints of {cls.__name__}", exc) from exc

    def _json_name(self, name: str, alias: Optional[str] = None) -> str:
        return alias or (self.rename(name) if self.rename else name)

    def _dataclass(self, data: Any, cls: type, path: str) -> Any:
        obj = self._expect(data, dict, path)
        hints = self._fields_of(cls, path)
        kwargs: dict[str, Any] = {}
        late: dict[str, Any] = {}
        known: set[str] = set()
        for f in dataclasses.fields(cls):
            opts = field_options(f)
            key = self._json_name(f.name, opts.get("alias"))
            known.add(key)
            if opts.get("exclude") or key not in obj:
                if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING and f.init:
                    raise self.fail(path, f"missing required field {key!r} for {cls.__name__}")
                continue
            value = self.decode(obj[key], hints.get(f.name, Any), f"{path}.{key}")
            (kwargs if f.init else late)[f.name] = value
        self._check_extra(obj, known, cls, path)
        try:
            instance = cls(**kwargs)
        except Exception as exc:
            raise self.fail(path, f"{cls.__name__}(...) failed", exc) from exc
        for name, value in late.items():
            object.__setattr__(instance, name, value)
        return instance

    def _namedtuple(self, data: Any, cls: Any, path: str) -> Any:
        hints = self._fields_of(cls, path)
        if isinstance(data, list):
            data = dict(zip(cls._fields, data))
        obj = self._expect(data, dict, path)
        kwargs = {}
        for name in cls._fields:
            key = self._json_name(name)
            if key in obj:
                kwargs[name] = self.decode(obj[key], hints.get(name, Any), f"{path}.{key}")
            elif name not in getattr(cls, "_field_defaults", {}):
                raise self.fail(path, f"missing required field {key!r} for {cls.__name__}")
        return cls(**kwargs)

    def _typeddict(self, data: Any, cls: Any, path: str) -> Any:
        obj = self._expect(data, dict, path)
        hints = self._fields_of(cls, path)
        required = getattr(cls, "__required_keys__", set(hints))
        out = {}
        for name, tp in hints.items():
            if name in obj:
                out[name] = self.decode(obj[name], tp, f"{path}.{name}")
            elif name in required:
                raise self.fail(path, f"missing required key {name!r} for {cls.__name__}")
        return out

    def _object(self, data: Any, cls: type, path: str) -> Any:
        """Plain classes: arguments of __init__, typed by its annotations (or the class annotations)."""
        obj = self._expect(data, dict, path)
        try:
            sig = inspect.signature(cls)
        except (TypeError, ValueError) as exc:
            raise self.fail(path, f"cannot inspect {cls.__name__}(...)", exc) from exc
        try:
            hints = typing.get_type_hints(cls.__init__)  # type: ignore[misc]
        except Exception:  # noqa: BLE001
            hints = {}
        try:
            hints = {**typing.get_type_hints(cls), **hints}
        except Exception:  # noqa: BLE001
            pass
        kwargs, known = {}, set()
        accepts_kwargs = any(p.kind is p.VAR_KEYWORD for p in sig.parameters.values())
        for name, param in sig.parameters.items():
            if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
                continue
            key = self._json_name(name)
            known.add(key)
            if key in obj:
                kwargs[name] = self.decode(obj[key], hints.get(name, Any), f"{path}.{key}")
            elif param.default is param.empty:
                raise self.fail(path, f"missing required field {key!r} for {cls.__name__}")
        if accepts_kwargs:
            for key, value in obj.items():
                if key not in known:
                    kwargs[key] = wrap(value)
        else:
            self._check_extra(obj, known, cls, path)
        try:
            return cls(**kwargs)
        except Exception as exc:
            raise self.fail(path, f"{cls.__name__}(...) failed", exc) from exc

    # ------------------------------------------------------------------ helpers
    def _check_extra(self, obj: dict, known: set, cls: type, path: str) -> None:  # type: ignore[type-arg]
        if self.extra == "forbid":
            extra = [k for k in obj if k not in known]
            if extra:
                raise self.fail(path, f"unknown field(s) for {cls.__name__}: {', '.join(map(repr, extra))}")

    def _key(self, key: str, tp: Any, path: str) -> Any:
        if tp in (Any, str):
            return key
        if tp is int or tp is float:
            try:
                return tp(key)
            except ValueError as exc:
                raise self.fail(path, f"dict key {key!r} is not a {tp.__name__}", exc) from exc
        return self.decode(key, tp, f"{path}.{key}")

    def _expect(self, data: Any, kind: type, path: str) -> Any:
        if isinstance(data, kind) and not (kind is int and isinstance(data, bool)):
            return data
        names: dict[type, str] = {list: "an array", dict: "an object", str: "a string"}
        raise self.fail(path, f"expected {names.get(kind, kind.__name__)}, got {_kind(data)}")


def _is_annotated(tp: Any) -> bool:
    return hasattr(typing, "Annotated") and typing.get_origin(tp) is typing.Annotated


def _is_typeddict(cls: type) -> bool:
    return isinstance(cls, type) and issubclass(cls, dict) and hasattr(cls, "__annotations__") \
        and hasattr(cls, "__total__")


def _union_rank(data: Any) -> Callable[[Any], int]:
    """Try the member that fits the JSON value best first (bool before int, int before float...)."""
    def rank(tp: Any) -> int:
        base = typing.get_origin(tp) or tp
        if isinstance(data, bool):
            return 0 if base is bool else 1
        if isinstance(data, int):
            return 0 if base is int else 1 if base is float else 2
        if isinstance(data, str):
            return 0 if base is str else 1
        return 1
    return rank


def _pad_fraction(text: str) -> str:
    head, _, rest = text.partition(".")
    digits = ""
    for ch in rest:
        if not ch.isdigit():
            break
        digits += ch
    tail = rest[len(digits):]
    digits = (digits + "000000")[:6] if digits else digits
    return f"{head}.{digits}{tail}"


_KINDS: dict[type, str] = {bool: "a boolean", int: "an integer", float: "a number", str: "a string",
                           list: "an array", dict: "an object"}


def _kind(data: Any) -> str:
    if data is None:
        return "null"
    kind = _KINDS.get(type(data), type(data).__name__)
    return f"{kind} {_short(data)}" if isinstance(data, (str, int, float)) else kind


def _short(data: Any) -> str:
    text = repr(data)
    return text if len(text) <= 40 else text[:37] + "..."


def _name(tp: Any) -> str:
    return "None" if tp is _NONE else getattr(tp, "__name__", None) or str(tp).replace("typing.", "")


def from_data(data: Any, cls: Any = Any, *, naming: NamingArg = None, extra: str = "ignore",
              strict: bool = True) -> Any:
    """Build an instance of ``cls`` (a dataclass, a class, ``list[User]``, ``dict[str, int]``…) from
    already-parsed JSON data. Without ``cls``, dicts become :class:`JsonObject`.
    """
    return Decoder(naming=naming, extra=extra, strict=strict).decode(data, cls)
