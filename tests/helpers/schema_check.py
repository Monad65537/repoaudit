"""Dependency-free validator for the JSON Schema keywords used by the report schema."""

import json
import math
import re
from typing import Any

from helpers.doc_tables import read_document

SCHEMA = json.loads(read_document("docs/report.schema.json"))
_KEYWORDS = {
    "$schema",
    "$defs",
    "$ref",
    "title",
    "description",
    "type",
    "required",
    "properties",
    "additionalProperties",
    "const",
    "enum",
    "pattern",
    "minLength",
    "minimum",
    "maximum",
    "items",
    "minItems",
    "maxItems",
    "uniqueItems",
    "allOf",
    "if",
    "then",
    "else",
}
_TYPE_CHECKS = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "boolean": lambda value: type(value) is bool,
    "null": lambda value: value is None,
    "integer": lambda value: (
        type(value) is int or (type(value) is float and math.isfinite(value) and value.is_integer())
    ),
    "number": lambda value: type(value) is int or (type(value) is float and math.isfinite(value)),
}


class SchemaError(AssertionError):
    """The JSON instance fails a constraint in the checked-in schema."""


def _matches(value: Any, schema: dict, path: str) -> bool:
    try:
        _validate(value, schema, path)
    except SchemaError:
        return False
    return True


def _validate(value: Any, schema: dict, path: str) -> None:
    unknown = schema.keys() - _KEYWORDS
    if unknown:
        raise RuntimeError(f"Unverified schema keywords: {sorted(unknown)}")
    if "$ref" in schema:
        reference = schema["$ref"].removeprefix("#/$defs/")
        _validate(value, SCHEMA["$defs"][reference], path)
    if "type" in schema:
        options = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPE_CHECKS[option](value) for option in options):
            raise SchemaError(f"{path}: expected {options}")
    if "const" in schema and value != schema["const"]:
        raise SchemaError(f"{path}: wrong constant")
    if "enum" in schema and value not in schema["enum"]:
        raise SchemaError(f"{path}: value is outside the enumeration")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        if set(schema.get("required", [])) - value.keys():
            raise SchemaError(f"{path}: required properties missing")
        if schema.get("additionalProperties") is False and value.keys() - properties.keys():
            raise SchemaError(f"{path}: unexpected properties")
        for key, item in value.items():
            if key in properties:
                _validate(item, properties[key], f"{path}.{key}")
    if isinstance(value, list):
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            raise SchemaError(f"{path}: wrong number of items")
        if schema.get("uniqueItems") and len(set(value)) != len(value):
            raise SchemaError(f"{path}: duplicate items")
        for index, item in enumerate(value):
            if "items" in schema:
                _validate(item, schema["items"], f"{path}[{index}]")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise SchemaError(f"{path}: string is too short")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            raise SchemaError(f"{path}: string fails its pattern")
    if type(value) in (float, int) and not (
        schema.get("minimum", value) <= value <= schema.get("maximum", value)
    ):
        raise SchemaError(f"{path}: number is outside its bounds")
    for part in schema.get("allOf", []):
        _validate(value, part, path)
    if "if" in schema:
        branch = "then" if _matches(value, schema["if"], path) else "else"
        _validate(value, schema.get(branch, {}), path)


def validate_report(report: object) -> None:
    """Check an instance against the supported structure and conditions of the report schema."""
    _validate(report, SCHEMA, "report")
