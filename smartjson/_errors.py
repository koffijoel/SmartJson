"""Exceptions. Every error raised by SmartJson is a :class:`SmartJsonError`.

Errors raised while walking a structure carry a ``path`` such as ``user.addresses[2].city``.
"""
from __future__ import annotations

__all__ = [
    "SmartJsonError", "SmartJsonSerializationError", "SmartJsonCircularDependencyError",
    "SmartJsonDeserializationError", "SmartJsonUnsupportedTypeError", "SmartJsonSchemaValidationError",
]


class SmartJsonError(Exception):
    """Base class of every SmartJson error."""

    def __init__(self, message: str, original_exception: BaseException | None = None, path: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.original_exception = original_exception
        self.path = path

    def __str__(self) -> str:
        text = f"{self.path}: {self.message}" if self.path and not self.message.startswith(self.path) else self.message
        if self.original_exception is not None:
            text += f" (Caused by: {type(self.original_exception).__name__} - {self.original_exception})"
        return text


class SmartJsonSerializationError(SmartJsonError):
    """Something could not be turned into JSON."""


class SmartJsonCircularDependencyError(SmartJsonSerializationError):
    """An object contains itself, directly or not."""

    def __init__(self, message: str = "Circular dependency detected during serialization",
                 object_id: int | None = None, original_exception: BaseException | None = None, path: str = "") -> None:
        super().__init__(message, original_exception, path)
        self.object_id = object_id


class SmartJsonDeserializationError(SmartJsonError):
    """JSON could not be read, or does not fit the requested type."""


class SmartJsonUnsupportedTypeError(SmartJsonError):
    """A value of a type SmartJson does not know how to convert (register an encoder for it)."""


class SmartJsonSchemaValidationError(SmartJsonError):
    """Data does not match a schema."""
