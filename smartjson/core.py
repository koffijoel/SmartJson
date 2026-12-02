"""Backward-compatible import path of the 2.x API: ``from smartjson.core import SmartJson``."""
from ._errors import *  # noqa: F401,F403
from ._legacy import *  # noqa: F401,F403
from ._legacy import _KObject  # noqa: F401
