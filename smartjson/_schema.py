"""Schema validation.

A schema is either a type (a dataclass, a class, ``list[User]``…): the data is valid when it can be
loaded as that type; or a dict in the SmartJson 2.x format:

    {"name": {"type": str, "required": True},
     "age": {"type": "int"},
     "address": {"type": dict, "schema": {...}},
     "tags": {"type": list, "item_type": str},
     "items": {"type": list, "item_schema": {...}}}

Types can be Python types or their names ("str", "int", "float", "bool", "list", "dict"), so a
schema can also live in a JSON file (see the ``smartjson validate`` command).
"""
from __future__ import annotations

from typing import Any, Mapping

from ._errors import SmartJsonDeserializationError, SmartJsonSchemaValidationError

__all__ = ["validate", "check_schema_dict"]

_NAMES = {"str": (str,), "string": (str,), "int": (int,), "integer": (int,), "float": (int, float),
          "number": (int, float), "bool": (bool,), "boolean": (bool,), "list": (list,), "array": (list,),
          "dict": (dict,), "object": (dict,), "null": (type(None),), "any": (object,)}


def _types(spec: Any, where: str) -> tuple:  # type: ignore[type-arg]
    if isinstance(spec, str):
        try:
            return _NAMES[spec.lower()]
        except KeyError:
            raise SmartJsonSchemaValidationError(f"unknown type {spec!r} in the schema", path=where) from None
    if isinstance(spec, type):
        if spec is float:
            return (int, float)
        return (dict, spec) if spec not in (str, int, bool, list, dict) else (spec,)
    if isinstance(spec, tuple) and all(isinstance(t, type) for t in spec):
        return spec
    raise SmartJsonSchemaValidationError(f"invalid type {spec!r} in the schema", path=where)


def _type_name(types: tuple) -> str:  # type: ignore[type-arg]
    return " or ".join(t.__name__ for t in types)


def _matches(value: Any, types: tuple) -> bool:  # type: ignore[type-arg]
    if isinstance(value, bool) and bool not in types and object not in types:
        return False                    # JSON true/false is not an integer
    return isinstance(value, types)


def check_schema_dict(data: Any, schema: Mapping[str, Any], path: str = "$") -> None:
    """Validate parsed JSON data against a 2.x-style schema dict. Raises SmartJsonSchemaValidationError."""
    if not isinstance(schema, Mapping):
        raise SmartJsonSchemaValidationError("a schema must be a dict", path=path)
    if not isinstance(data, dict):
        raise SmartJsonSchemaValidationError(f"expected an object, got {type(data).__name__}", path=path)
    for name, props in schema.items():
        where = f"{path}.{name}"
        if not isinstance(props, Mapping):
            raise SmartJsonSchemaValidationError("field properties must be a dict", path=where)
        if name not in data:
            if props.get("required"):
                raise SmartJsonSchemaValidationError(f"missing required field {name!r}", path=path)
            continue
        value = data[name]
        if value is None and props.get("nullable"):
            continue
        if "type" in props:
            types = _types(props["type"], where)
            if not _matches(value, types):
                raise SmartJsonSchemaValidationError(
                    f"expected {_type_name(types)}, got {type(value).__name__}", path=where)
        if "enum" in props and value not in props["enum"]:
            raise SmartJsonSchemaValidationError(f"{value!r} is not one of {list(props['enum'])!r}", path=where)
        if "schema" in props:
            check_schema_dict(value, props["schema"], where)
        if "item_type" in props or "item_schema" in props:
            if not isinstance(value, list):
                raise SmartJsonSchemaValidationError(f"expected list, got {type(value).__name__}", path=where)
            item_types = _types(props["item_type"], where) if "item_type" in props else None
            for i, item in enumerate(value):
                item_path = f"{where}[{i}]"
                if item_types and not _matches(item, item_types):
                    raise SmartJsonSchemaValidationError(
                        f"expected {_type_name(item_types)}, got {type(item).__name__}", path=item_path)
                if "item_schema" in props:
                    check_schema_dict(item, props["item_schema"], item_path)


def validate(data: Any, schema: Any) -> None:
    """Raise :class:`SmartJsonSchemaValidationError` (with the path of the problem) if ``data`` does
    not match ``schema``. ``data`` is parsed JSON data, or a JSON string.
    """
    from ._api import parse_json
    if isinstance(data, (str, bytes, bytearray)):
        data = parse_json(data)
    if isinstance(schema, Mapping):
        check_schema_dict(data, schema)
        return
    from ._decode import from_data
    try:
        from_data(data, schema, extra="ignore")
    except SmartJsonDeserializationError as exc:
        raise SmartJsonSchemaValidationError(exc.message, original_exception=exc.original_exception,
                                             path=exc.path) from exc
