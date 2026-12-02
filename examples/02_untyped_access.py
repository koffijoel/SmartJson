"""No class at hand: loads() returns JsonObject, a dict you can read with dots."""
import smartjson

config = smartjson.loads('{"server": {"host": "localhost", "port": 8080}, "x-debug": true}')

print(config.server.host, config.server.port)   # dots...
print(config["x-debug"])                         # ...or keys, for names that are not identifiers
print(isinstance(config, dict))                  # it is still a plain dict
