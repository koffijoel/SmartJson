# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.0.0] - 2026-12-02

A rewrite of the engine: no dependencies, fully typed, Python 3.9+. The 2.x `SmartJson` class keeps
working unchanged (with a DeprecationWarning), so existing code does not break.

### Added
- `dumps` / `loads` / `dump` / `load`, `to_data` / `from_data`: the new API.
- **Typed loading**: `loads(text, Order)` rebuilds dataclasses, NamedTuples, TypedDicts and plain
  classes from their type hints, including `list[...]`, `dict[...]`, `tuple[...]`, `set[...]`,
  `Optional`, `Union`, `Literal`, `Annotated`.
- **Modern types**: datetime/date/time in ISO 8601 with time zones (and `Z`), timedelta, Decimal
  without precision loss, UUID, Path, bytes (base64), complex, Enum/IntEnum, set/frozenset/deque.
- **Custom types**: `@smartjson.encoder(T)`, `@smartjson.decoder(T)`, `register()`; `__json__()` /
  `to_json()` hooks.
- **Field options**: `smartjson.field(alias=..., exclude=...)`, `naming="camel" | "pascal" | "snake" |
  "kebab"` or a function, `omit_none`, `extra="forbid"`, `strict=False`.
- `JsonObject`: what `loads()` returns without a type, a dict with attribute access.
- `validate(data, schema)`: against a type or the 2.x schema format (plus `enum` and `nullable`),
  with the path of the error.
- Command line `smartjson` (`format`, `validate`, `get`, `convert`), also `python -m smartjson`.
- Errors carry a `path` such as `$.items[1].item_id`.
- Atomic file writes; `py.typed`; strict mypy; CI on Python 3.9 to 3.13; automatic releases.

### Fixed (new API; the 2.x class keeps its output for compatibility)
- `None` was written as `""`: it is `null`.
- Dates came back as strings unless they had exactly one format.
- Objects were wrapped in `{"ClassName": ...}`; dicts inside lists were wrapped in an extra list.

### Removed
- Python 2.7 and 3.x < 3.9 support (it could not run there anyway), the `six` dependency,
  `setup.py`, leftover generated notes in the source, committed `__pycache__` and sample outputs.

## [2.1.0] - 2025-06-05

### Added
- **Schema Validation**: Implemented comprehensive schema validation for both serialization and deserialization.
  - Users can define schemas using Python dictionaries to specify expected types, required fields, and nested structures.
  - Validation is triggered by passing a `schema` argument to `serialize()`, `serializeToJsonFile()`, `toObject()`, and `toObjectFromFile()`.
  - Introduces `SmartJsonSchemaValidationError` for detailed error reporting.
- **`examples/` Directory**: Created a new `examples/` directory with detailed example scripts:
  - `01_basic_serialization_deserialization.py`
  - `02_nested_data_and_types.py`
  - `03_schema_validation_demo.py`
  - `04_file_operations.py`
- **GitHub Actions Workflows**:
  - CI workflow (`ci.yml`) for automated testing across Python 2.7, 3.6-3.11.
  - Release workflow (`release.yml`) to build and create GitHub releases on tagged commits.
  - Release Drafter workflow (`release-drafter.yml`) and configuration (`.github/release-drafter.yml`) to automate drafting of release notes.
- **CI Status Badge**: Added a GitHub Actions CI status badge to `README.md`.

### Changed
- **Python Compatibility**:
  - Major overhaul to ensure compatibility with Python 2.7 and Python 3.6+.
  - Integrated `six` library for handling version differences (e.g., string types, iterators).
  - Updated file I/O to use `io.open` with UTF-8 encoding for consistent behavior.
  - Added `enum34` dependency in `setup.py` for Python versions older than 3.4 to support `Enum`.
- **Project Structure**:
  - Renamed the internal `scripts` folder to `smartjson` to follow standard Python packaging conventions.
  - Updated all relevant import statements in the library, tests, and examples.
- **Documentation (`README.md`)**:
  - Complete rewrite and restructuring for improved clarity, comprehensiveness, and user guidance.
  - New sections for Overview, Features, Installation, Quick Start, Core Concepts & Usage, Supported Data Types, Schema Validation details, and Detailed Examples.
- **Top-Level Example (`example.py`)**:
  - Refactored into a concise "Quick Start" guide, directing users to the more detailed scripts in the `examples/` folder.
- **Internal Error Handling**:
  - Refined internal error handling with more specific custom exceptions (`SmartJsonSerializationError`, `SmartJsonDeserializationError`, `SmartJsonCircularDependencyError`, `SmartJsonUnsupportedTypeError`, `SmartJsonSchemaValidationError`) all inheriting from a base `SmartJsonError`.
- **Circular Dependency Detection**:
  - Robust mechanism implemented to detect and report circular dependencies during the serialization process, raising `SmartJsonCircularDependencyError`.

### Fixed
- (This set of tasks primarily focused on new features and refactoring. Any specific bug fixes from prior unversioned work would be listed here based on project history.)

## [2.0.3] - (Previous version)
- (This is a placeholder. Actual changes for 2.0.3 would be listed here based on project history. For the current exercise, 2.1.0 is the focus.)

---
*Note to user: Please replace YYYY-MM-DD with the actual release date for version 2.1.0.*
