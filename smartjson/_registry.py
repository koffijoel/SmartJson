"""Custom encoders and decoders, naming conventions and field options."""
from __future__ import annotations

import dataclasses
import re
from typing import Any, Callable, Dict, Mapping, Optional, Type, TypeVar, Union

__all__ = ["encoder", "decoder", "register", "unregister", "field", "Naming", "naming_function", "FIELD_KEY"]

T = TypeVar("T")
FIELD_KEY = "smartjson"                     # key of the options in dataclasses.field(metadata=...)

_ENCODERS: Dict[type, Callable[[Any], Any]] = {}
_DECODERS: Dict[type, Callable[[Any], Any]] = {}


def encoder(cls: type) -> Callable[[Callable[[Any], Any]], Callable[[Any], Any]]:
    """Register how to turn instances of ``cls`` (and its subclasses) into JSON-compatible data.

    >>> @encoder(Money)
    ... def _(m): return {"amount": str(m.amount), "currency": m.currency}
    """
    def wrap(func: Callable[[Any], Any]) -> Callable[[Any], Any]:
        _ENCODERS[cls] = func
        return func
    return wrap


def decoder(cls: Type[T]) -> Callable[[Callable[[Any], T]], Callable[[Any], T]]:
    """Register how to build a ``cls`` from JSON data when ``cls`` is the requested type."""
    def wrap(func: Callable[[Any], T]) -> Callable[[Any], T]:
        _DECODERS[cls] = func
        return func
    return wrap


def register(cls: type, *, encode: Optional[Callable[[Any], Any]] = None,
             decode: Optional[Callable[[Any], Any]] = None) -> None:
    """Non-decorator form: ``register(Money, encode=..., decode=...)``."""
    if encode is not None:
        _ENCODERS[cls] = encode
    if decode is not None:
        _DECODERS[cls] = decode


def unregister(cls: type) -> None:
    _ENCODERS.pop(cls, None)
    _DECODERS.pop(cls, None)


def find_encoder(obj: Any) -> Optional[Callable[[Any], Any]]:
    for klass in type(obj).__mro__:
        enc = _ENCODERS.get(klass)
        if enc is not None:
            return enc
    return None


def find_decoder(cls: Any) -> Optional[Callable[[Any], Any]]:
    return _DECODERS.get(cls) if isinstance(cls, type) else None


def field(*, alias: Optional[str] = None, exclude: bool = False, **kwargs: Any) -> Any:
    """A ``dataclasses.field`` with SmartJson options.

    - ``alias``: the JSON key for this field (wins over the naming convention);
    - ``exclude``: never written to JSON (the field needs a default to be loaded back).

    Other arguments (``default``, ``default_factory``…) go to ``dataclasses.field``.
    """
    metadata = dict(kwargs.pop("metadata", None) or {})
    metadata[FIELD_KEY] = {"alias": alias, "exclude": exclude}
    return dataclasses.field(metadata=metadata, **kwargs)


def field_options(f: dataclasses.Field) -> Mapping[str, Any]:  # type: ignore[type-arg]
    return f.metadata.get(FIELD_KEY, {}) if f.metadata else {}


_WORDS = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\d|\W|$)|[A-Z]?[a-z]+|[A-Z]+|\d+")


def _words(name: str) -> list:  # type: ignore[type-arg]
    return [w.lower() for w in _WORDS.findall(name)]


class Naming:
    """Key naming conventions for the fields of dataclasses and objects."""

    @staticmethod
    def camel(name: str) -> str:
        words = _words(name)
        return words[0] + "".join(w.capitalize() for w in words[1:]) if words else name

    @staticmethod
    def pascal(name: str) -> str:
        return "".join(w.capitalize() for w in _words(name)) or name

    @staticmethod
    def snake(name: str) -> str:
        return "_".join(_words(name)) or name

    @staticmethod
    def kebab(name: str) -> str:
        return "-".join(_words(name)) or name


NamingArg = Union[None, str, Callable[[str], str]]


def naming_function(naming: NamingArg) -> Optional[Callable[[str], str]]:
    """``"camel"``, ``"pascal"``, ``"snake"``, ``"kebab"``, a callable, or ``None`` (names kept as is)."""
    if naming is None or callable(naming):
        return naming
    try:
        return getattr(Naming, naming)  # type: ignore[no-any-return]
    except AttributeError:
        raise ValueError(f"unknown naming {naming!r}: use camel, pascal, snake, kebab or a function") from None
