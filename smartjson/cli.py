"""Command line: smartjson format | validate | get | convert (also ``python -m smartjson``)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any, List, Optional

from . import __version__
from ._api import dump, parse_json
from ._errors import SmartJsonError
from ._registry import naming_function
from ._schema import check_schema_dict

_TOKEN = re.compile(r"\.?([^.\[\]]+)|\[(-?\d+)\]")


def _read(path: str) -> Any:
    if path == "-":
        return parse_json(sys.stdin.buffer.read())
    try:
        with open(path, "rb") as fh:
            return parse_json(fh.read())
    except FileNotFoundError:
        raise SmartJsonError(f"file not found: {path}") from None
    except SmartJsonError as exc:
        exc.message = f"{path}: {exc.message}"
        raise


def _write(data: Any, args: argparse.Namespace, path: Optional[str] = None) -> None:
    indent = None if args.compact else args.indent
    if path and path != "-" and getattr(args, "in_place", False):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=indent, sort_keys=args.sort_keys, ensure_ascii=False)
            fh.write("\n")
        return
    sys.stdout.write(json.dumps(data, indent=indent, sort_keys=args.sort_keys, ensure_ascii=False) + "\n")


def query(data: Any, expr: str) -> Any:
    """``users[0].name``, ``config.servers[-1]``; a leading ``$`` or ``.`` is accepted."""
    expr = expr.strip()
    if expr.startswith("$"):
        expr = expr[1:]
    pos, current, where = 0, data, "$"
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m or m.end() == pos:
            raise SmartJsonError(f"invalid path near {expr[pos:]!r}")
        pos = m.end()
        key, index = m.group(1), m.group(2)
        if index is not None:
            if not isinstance(current, list):
                raise SmartJsonError(f"{where} is not an array")
            try:
                current = current[int(index)]
            except IndexError:
                raise SmartJsonError(f"{where} has no item {index}") from None
            where += f"[{index}]"
        else:
            if not isinstance(current, dict) or key not in current:
                raise SmartJsonError(f"{where} has no key {key!r}")
            current = current[key]
            where += f".{key}"
    return current


def rename_keys(data: Any, func: Any) -> Any:
    if isinstance(data, dict):
        return {func(k) if isinstance(k, str) else k: rename_keys(v, func) for k, v in data.items()}
    if isinstance(data, list):
        return [rename_keys(v, func) for v in data]
    return data


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="smartjson", description="Format, validate, query and convert JSON files.")
    p.add_argument("-V", "--version", action="version", version=f"smartjson {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def output_options(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--indent", type=int, default=2, help="spaces per level (default: 2)")
        sp.add_argument("--compact", action="store_true", help="one line, no spaces")
        sp.add_argument("--sort-keys", action="store_true", help="sort object keys")

    f = sub.add_parser("format", help="pretty-print (or compact) JSON")
    f.add_argument("files", nargs="+", help="JSON files, or - for stdin")
    f.add_argument("-i", "--in-place", action="store_true", help="rewrite the files instead of printing")
    output_options(f)

    v = sub.add_parser("validate", help="check that files are valid JSON, optionally against a schema")
    v.add_argument("files", nargs="+")
    v.add_argument("--schema", help="schema file (JSON, SmartJson schema format with type names)")

    g = sub.add_parser("get", help="print the value at a path, e.g. users[0].name")
    g.add_argument("file")
    g.add_argument("path")
    g.add_argument("--raw", action="store_true", help="print strings without quotes")
    output_options(g)

    c = sub.add_parser("convert", help="rename every key: camel, snake, pascal or kebab case")
    c.add_argument("file")
    c.add_argument("--naming", required=True, choices=["camel", "snake", "pascal", "kebab"])
    c.add_argument("-o", "--output", help="write to this file instead of stdout")
    output_options(c)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "format":
            for path in args.files:
                _write(_read(path), args, path)
        elif args.command == "validate":
            schema = _read(args.schema) if args.schema else None
            bad = 0
            for path in args.files:
                try:
                    data = _read(path)
                    if schema is not None:
                        check_schema_dict(data, schema)
                    print(f"ok      {path}")
                except SmartJsonError as exc:
                    bad += 1
                    print(f"invalid {path}: {exc}")
            return 1 if bad else 0
        elif args.command == "get":
            value = query(_read(args.file), args.path)
            if args.raw and isinstance(value, str):
                print(value)
            else:
                _write(value, args)
        elif args.command == "convert":
            data = rename_keys(_read(args.file), naming_function(args.naming))
            if args.output:
                dump(data, args.output, indent=None if args.compact else args.indent, sort_keys=args.sort_keys)
            else:
                _write(data, args)
    except SmartJsonError as exc:
        print(f"smartjson: {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:                          # pragma: no cover - e.g. piped into head
        return 0
    return 0
