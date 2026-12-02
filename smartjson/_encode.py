"""Python objects -> JSON-compatible data (dict, list, str, int, float, bool, None)."""
from __future__ import annotations

import base64
import dataclasses
import datetime as dt
import decimal
import enum
import math
import uuid
from collections import deque
from collections.abc import Mapping
from pathlib import PurePath
from typing import Any, Callable, Optional

from ._errors import SmartJsonCircularDependencyError, SmartJsonSerializationError, SmartJsonUnsupportedTypeError
from ._registry import NamingArg, field_options, find_encoder, naming_function

__all__ = ["to_data", "Encoder"]

_SCALARS = (str, int, float, bool, type(None))


class Encoder:
    """Walks an object graph once. Options:

    - ``naming``: convention for object/dataclass field names (``"camel"``, ``"snake"``…);
    - ``omit_none``: leave out fields whose value is ``None``;
    - ``sort_sets``: write sets in sorted order when possible (stable output);
    - ``allow_nan``: accept NaN / Infinity floats (not valid JSON, refused by default).
    """

    def __init__(self, *, naming: NamingArg = None, omit_none: bool = False, sort_sets: bool = True,
                 allow_nan: bool = False) -> None:
        self.rename: Optional[Callable[[str], str]] = naming_function(naming)
        self.omit_none = omit_none
        self.sort_sets = sort_sets
        self.allow_nan = allow_nan
        self._active: set[int] = set()

    # ------------------------------------------------------------------ entry
    def encode(self, obj: Any, path: str = "$") -> Any:
        if isinstance(obj, _SCALARS) and not isinstance(obj, enum.Enum):
            if isinstance(obj, float) and not self.allow_nan and not math.isfinite(obj):
                raise SmartJsonSerializationError(f"{obj} is not valid JSON (pass allow_nan=True to keep it)",
                                                  path=path)
            return obj
        custom = find_encoder(obj)
        if custom is not None:
            try:
                return self.encode(custom(obj), path)
            except (SmartJsonSerializationError, SmartJsonUnsupportedTypeError):
                raise
            except Exception as exc:
                raise SmartJsonSerializationError(f"custom encoder for {type(obj).__name__} failed",
                                                  original_exception=exc, path=path) from exc
        simple = self._simple(obj)
        if simple is not _NOPE:
            return simple
        oid = id(obj)
        if oid in self._active:
            raise SmartJsonCircularDependencyError(
                f"circular reference: a {type(obj).__name__} contains itself", object_id=oid, path=path)
        self._active.add(oid)
        try:
            return self._container(obj, path)
        finally:
            self._active.discard(oid)

    # ------------------------------------------------------------------ leaves
    def _simple(self, obj: Any) -> Any:
        if isinstance(obj, enum.Enum):
            return self.encode(obj.value)
        if isinstance(obj, (dt.datetime, dt.date, dt.time)):
            return obj.isoformat()
        if isinstance(obj, dt.timedelta):
            return obj.total_seconds()
        if isinstance(obj, decimal.Decimal):
            return str(obj)
        if isinstance(obj, (uuid.UUID, PurePath)):
            return str(obj)
        if isinstance(obj, (bytes, bytearray, memoryview)):
            return base64.b64encode(bytes(obj)).decode("ascii")
        if isinstance(obj, complex):
            return {"real": obj.real, "imag": obj.imag}
        return _NOPE

    # ------------------------------------------------------------------ containers
    def _container(self, obj: Any, path: str) -> Any:
        if isinstance(obj, Mapping):
            return {self._key(k, path): self.encode(v, f"{path}.{k}") for k, v in obj.items()}
        if _is_namedtuple(obj):
            return self._fields(((f, getattr(obj, f)) for f in obj._fields), path)
        if isinstance(obj, (list, tuple, deque)):
            return [self.encode(v, f"{path}[{i}]") for i, v in enumerate(obj)]
        if isinstance(obj, (set, frozenset)):
            items = list(obj)
            if self.sort_sets:
                try:
                    items.sort()
                except TypeError:
                    pass
            return [self.encode(v, f"{path}[{i}]") for i, v in enumerate(items)]
        hook = getattr(obj, "__json__", None) or getattr(obj, "to_json", None)
        if callable(hook) and not isinstance(obj, type):
            return self.encode(hook(), path)
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            return self._dataclass(obj, path)
        if isinstance(obj, type):
            raise SmartJsonUnsupportedTypeError(f"cannot serialize the class {obj.__name__} itself", path=path)
        attrs = _public_attributes(obj)
        if attrs is None:
            raise SmartJsonUnsupportedTypeError(
                f"cannot serialize {type(obj).__name__}: register an encoder with @smartjson.encoder", path=path)
        return self._fields(attrs, path)

    def _dataclass(self, obj: Any, path: str) -> dict:  # type: ignore[type-arg]
        out = {}
        for f in dataclasses.fields(obj):
            opts = field_options(f)
            if opts.get("exclude"):
                continue
            value = getattr(obj, f.name)
            if value is None and self.omit_none:
                continue
            key = opts.get("alias") or (self.rename(f.name) if self.rename else f.name)
            out[key] = self.encode(value, f"{path}.{f.name}")
        return out

    def _fields(self, items: Any, path: str) -> dict:  # type: ignore[type-arg]
        out = {}
        for name, value in items:
            if value is None and self.omit_none:
                continue
            out[self.rename(name) if self.rename else name] = self.encode(value, f"{path}.{name}")
        return out

    def _key(self, key: Any, path: str) -> str:
        if isinstance(key, str):
            return key
        if isinstance(key, enum.Enum):
            key = key.value
            if isinstance(key, str):
                return key
        if isinstance(key, (bool, int, float, type(None), uuid.UUID, decimal.Decimal, dt.date, PurePath)):
            if isinstance(key, bool) or key is None:
                return {True: "true", False: "false", None: "null"}[key]
            return key.isoformat() if isinstance(key, dt.date) else str(key)
        raise SmartJsonUnsupportedTypeError(f"dict key of type {type(key).__name__} cannot become a JSON key",
                                            path=path)


_NOPE = object()


def _is_namedtuple(obj: Any) -> bool:
    return isinstance(obj, tuple) and hasattr(obj, "_fields") and hasattr(obj, "_asdict")


def _public_attributes(obj: Any) -> Optional[list]:  # type: ignore[type-arg]
    """Public instance attributes (from __dict__ and __slots__), or None when the object has none."""
    names: list[str] = []
    if hasattr(obj, "__dict__"):
        names.extend(vars(obj))
    for klass in type(obj).__mro__:
        for slot in getattr(klass, "__slots__", ()):
            if isinstance(slot, str) and slot not in names and slot not in ("__dict__", "__weakref__"):
                names.append(slot)
    if not hasattr(obj, "__dict__") and not names:
        return None
    out = []
    for name in names:
        if name.startswith("_"):
            continue
        try:
            out.append((name, getattr(obj, name)))
        except AttributeError:          # unset slot
            continue
    return out


def to_data(obj: Any, *, naming: NamingArg = None, omit_none: bool = False, sort_sets: bool = True,
            allow_nan: bool = False) -> Any:
    """Turn ``obj`` into plain JSON-compatible Python data, without producing a string.

    Supports dataclasses, NamedTuples, plain objects (public attributes), objects with a
    ``__json__()`` / ``to_json()`` method, Enum, datetime/date/time (ISO 8601), timedelta (seconds),
    Decimal and UUID and Path (strings), bytes (base64), complex, set/frozenset/tuple/deque (lists),
    and any type with a registered encoder.
    """
    return Encoder(naming=naming, omit_none=omit_none, sort_sets=sort_sets, allow_nan=allow_nan).encode(obj)
