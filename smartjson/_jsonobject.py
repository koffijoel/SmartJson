"""JsonObject: what ``loads()`` returns when no type is given. A dict you can also read with dots."""
from __future__ import annotations

from typing import Any

__all__ = ["JsonObject", "wrap"]


class JsonObject(dict):  # type: ignore[type-arg]
    """A ``dict`` whose keys can also be read and written as attributes.

    >>> user = JsonObject({"name": "Ada", "x-id": 1})
    >>> user.name, user["x-id"]
    ('Ada', 1)

    Keys that are not valid identifiers (or clash with dict methods, like ``items``) stay
    reachable with ``obj["key"]``. It is a real dict: ``json.dumps(obj)`` works unchanged.
    """

    __slots__ = ()

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"no key {name!r} (keys: {', '.join(map(str, self.keys())) or 'none'})") from None

    def __setattr__(self, name: str, value: Any) -> None:
        self[name] = value

    def __delattr__(self, name: str) -> None:
        try:
            del self[name]
        except KeyError:
            raise AttributeError(name) from None

    def __dir__(self) -> list:  # type: ignore[type-arg]
        return sorted(set(dir(dict)) | {k for k in self.keys() if isinstance(k, str) and k.isidentifier()})

    def __repr__(self) -> str:
        return f"JsonObject({dict.__repr__(self)})"


def wrap(data: Any) -> Any:
    """Turn every dict of a decoded JSON tree into a JsonObject (lists are kept as lists)."""
    if isinstance(data, dict):
        return JsonObject({k: wrap(v) for k, v in data.items()})
    if isinstance(data, list):
        return [wrap(v) for v in data]
    return data
