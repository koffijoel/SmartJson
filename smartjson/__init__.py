"""SmartJson: JSON for real Python objects.

    import smartjson

    text = smartjson.dumps(order, indent=2, naming="camel")   # dataclasses, Enum, datetime, Decimal...
    order = smartjson.loads(text, Order, naming="camel")       # back to real, typed objects
    data = smartjson.loads(text)                               # JsonObject: data.customer.name

The 2.x ``SmartJson`` class is still available (see the README for the migration).
"""
from ._api import dump, dumps, load, loads
from ._decode import Decoder, from_data
from ._encode import Encoder, to_data
from ._errors import (
                      SmartJsonCircularDependencyError,
                      SmartJsonDeserializationError,
                      SmartJsonError,
                      SmartJsonSchemaValidationError,
                      SmartJsonSerializationError,
                      SmartJsonUnsupportedTypeError,
)
from ._jsonobject import JsonObject
from ._legacy import SmartJson
from ._registry import Naming, decoder, encoder, field, register, unregister
from ._schema import validate

__version__ = "3.0.0"

__all__ = [
    "dumps", "loads", "dump", "load", "to_data", "from_data", "validate",
    "encoder", "decoder", "register", "unregister", "field", "Naming", "JsonObject", "Encoder", "Decoder",
    "SmartJsonError", "SmartJsonSerializationError", "SmartJsonCircularDependencyError",
    "SmartJsonDeserializationError", "SmartJsonUnsupportedTypeError", "SmartJsonSchemaValidationError",
    "SmartJson",
]
