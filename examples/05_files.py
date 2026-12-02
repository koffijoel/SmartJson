"""Files: atomic writes, folders created for you."""
import os
import tempfile
from dataclasses import dataclass

import smartjson


@dataclass
class Settings:
    theme: str = "dark"
    font_size: int = 14


path = os.path.join(tempfile.mkdtemp(), "app", "settings.json")
smartjson.dump(Settings(font_size=16), path)         # creates app/, writes atomically, indent=2
print(open(path).read())
print(smartjson.load(path, Settings))
