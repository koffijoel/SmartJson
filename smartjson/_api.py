"""Public functions: dumps / loads / dump / load."""
from __future__ import annotations

import json
import os
from typing import IO, Any, Optional, Type, TypeVar, Union, overload

from ._decode import Decoder
from ._encode import Encoder
from ._errors import SmartJsonDeserializationError, SmartJsonError, SmartJsonSerializationError
from ._registry import NamingArg

__all__ = ["dumps", "loads", "dump", "load", "parse_json"]

T = TypeVar("T")
PathLike = Union[str, "os.PathLike[str]"]


def dumps(obj: Any, *, indent: Optional[int] = None, sort_keys: bool = False, naming: NamingArg = None,
          omit_none: bool = False, ensure_ascii: bool = False, allow_nan: bool = False, schema: Any = None) -> str:
    """Serialize ``obj`` to a JSON string.

    ``indent`` pretty-prints, ``naming`` renames object fields (``"camel"``, ``"snake"``, ``"pascal"``,
    ``"kebab"`` or a function), ``omit_none`` drops ``None`` fields, ``schema`` validates the
    produced data first (a type or a schema dict).
    """
    data = Encoder(naming=naming, omit_none=omit_none, allow_nan=allow_nan).encode(obj)
    if schema is not None:
        from ._schema import validate
        validate(data, schema)
    try:
        return json.dumps(data, indent=indent, sort_keys=sort_keys, ensure_ascii=ensure_ascii, allow_nan=allow_nan)
    except (TypeError, ValueError) as exc:          # pragma: no cover - the encoder already checked
        raise SmartJsonSerializationError("json.dumps failed", original_exception=exc) from exc


def parse_json(text: Union[str, bytes, bytearray]) -> Any:
    if isinstance(text, (bytes, bytearray)):
        try:
            text = bytes(text).decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise SmartJsonDeserializationError("input is not valid UTF-8", original_exception=exc) from exc
    if not isinstance(text, str):
        raise SmartJsonDeserializationError(f"expected a JSON string or bytes, got {type(text).__name__}")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise SmartJsonDeserializationError(f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}",
                                            original_exception=exc) from exc


@overload
def loads(text: Union[str, bytes, bytearray], cls: Type[T], *, naming: NamingArg = ..., extra: str = ...,
          strict: bool = ..., schema: Any = ...) -> T: ...
@overload  # noqa: E302
def loads(text: Union[str, bytes, bytearray], cls: Any = ..., *, naming: NamingArg = ..., extra: str = ...,
          strict: bool = ..., schema: Any = ...) -> Any: ...


def loads(text: Union[str, bytes, bytearray], cls: Any = Any, *, naming: NamingArg = None, extra: str = "ignore",
          strict: bool = True, schema: Any = None) -> Any:
    """Parse JSON and build ``cls`` from it (``User``, ``list[User]``, ``dict[str, float]``…).

    Without ``cls``, objects become :class:`JsonObject` (a dict with attribute access).
    ``extra="forbid"`` rejects unknown fields, ``strict=False`` accepts numbers written as strings,
    ``schema`` validates the parsed data first (a type or a schema dict).
    """
    data = parse_json(text)
    if schema is not None:
        from ._schema import validate
        validate(data, schema)
    return Decoder(naming=naming, extra=extra, strict=strict).decode(data, cls)


def dump(obj: Any, target: Union[PathLike, IO[str]], **options: Any) -> None:
    """Write ``obj`` as JSON to a path (parent folders are created) or an open text file.

    Paths are written atomically: a crash cannot leave a half-written file. Default ``indent=2``.
    """
    options.setdefault("indent", 2)
    text = dumps(obj, **options) + "\n"
    if hasattr(target, "write"):
        target.write(text)
        return
    path = os.fspath(target)
    folder = os.path.dirname(path) or "."
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        os.makedirs(folder, exist_ok=True)
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise SmartJsonSerializationError(f"cannot write {path}", original_exception=exc) from exc


def load(source: Union[PathLike, IO[str], IO[bytes]], cls: Any = Any, **options: Any) -> Any:
    """Read JSON from a path or an open file and build ``cls`` from it (see :func:`loads`)."""
    if hasattr(source, "read"):
        return loads(source.read(), cls, **options)
    path = os.fspath(source)
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError as exc:
        raise SmartJsonDeserializationError(f"JSON file not found: {path}", original_exception=exc) from exc
    except OSError as exc:
        raise SmartJsonDeserializationError(f"cannot read {path}", original_exception=exc) from exc
    try:
        return loads(raw, cls, **options)
    except SmartJsonError as exc:
        exc.message = f"{path}: {exc.message}"
        raise
