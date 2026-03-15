from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

JsonScalar = str | int | float | bool | None
JsonValue = JsonScalar | dict[str, "JsonValue"] | list["JsonValue"]
Instruction = dict[str, Any]

DEFAULT_CAROUSEL_MAX_ITEMS = 4
DEFAULT_TABLE_MIN_ITEMS = 8
DEFAULT_TABLE_MAX_COLUMNS = 6
DEFAULT_MAX_DEPTH = 4
MAX_CHILD_FIELDS = 6


def is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def is_object(value: Any) -> bool:
    return isinstance(value, Mapping)


def is_sequence_value(value: Any) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))


def humanize(name: str) -> str:
    cleaned = name.replace("_", " ").replace("-", " ").strip()
    if not cleaned:
        return "Value"
    return " ".join(part.capitalize() for part in cleaned.split())


def ordered_keys(records: list[Mapping[str, Any]]) -> list[str]:
    keys: list[str] = []
    for record in records:
        for key in record:
            if key not in keys:
                keys.append(key)
    return keys


def sample_non_null(values: Sequence[Any]) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def flatten_object_array_score(records: list[Mapping[str, Any]]) -> tuple[int, float]:
    keys = ordered_keys(records)
    scalar_cells = 0
    total_cells = 0

    for record in records:
        for key in keys:
            total_cells += 1
            if is_scalar(record.get(key)):
                scalar_cells += 1

    ratio = scalar_cells / total_cells if total_cells else 0.0
    return len(keys), ratio


def build_item_contents(
    records: list[Mapping[str, Any]],
    depth: int,
    analysis: list[dict[str, str]],
    *,
    carousel_max_items: int,
    table_min_items: int,
    table_max_columns: int,
) -> list[Instruction]:
    contents: list[Instruction] = []

    for key in ordered_keys(records)[:MAX_CHILD_FIELDS]:
        sample_value = sample_non_null([record.get(key) for record in records])
        instruction, reason = infer_instruction_for_field(
            key,
            sample_value,
            depth - 1,
            analysis,
            nested=True,
            carousel_max_items=carousel_max_items,
            table_min_items=table_min_items,
            table_max_columns=table_max_columns,
        )
        if instruction is None:
            continue

        contents.append(instruction)
        analysis.append({"field": key, "component": instruction["type"], "reason": reason})

    return contents


def infer_array_instruction(
    field: str,
    value: Sequence[Any],
    depth: int,
    analysis: list[dict[str, str]],
    *,
    carousel_max_items: int,
    table_min_items: int,
    table_max_columns: int,
) -> tuple[Instruction, str]:
    if not value:
        return ({"type": "list", "field": field, "label": humanize(field)}, "Empty arrays default to list for a simple fallback view.")

    if all(is_scalar(item) for item in value):
        return ({"type": "list", "field": field, "label": humanize(field)}, "Arrays of primitive values are best rendered as a list.")

    if all(is_object(item) for item in value):
        records = [item for item in value if isinstance(item, Mapping)]
        column_count, scalar_ratio = flatten_object_array_score(records)

        if len(records) >= table_min_items and column_count <= table_max_columns and scalar_ratio >= 0.8:
            return (
                {"type": "table", "field": field, "label": humanize(field)},
                "Large, flat arrays of objects are better suited to a table.",
            )

        contents = (
            build_item_contents(
                records,
                depth,
                analysis,
                carousel_max_items=carousel_max_items,
                table_min_items=table_min_items,
                table_max_columns=table_max_columns,
            )
            if depth > 0
            else []
        )

        if len(records) <= carousel_max_items:
            return (
                {
                    "type": "carousel",
                    "field": field,
                    "label": humanize(field),
                    "contents": contents,
                },
                "Small arrays of objects are better suited to a carousel of cards.",
            )

        return (
            {
                "type": "accordion",
                "field": field,
                "label": humanize(field),
                "contents": contents,
            },
            "Medium or nested arrays of objects are better suited to an accordion.",
        )

    return ({"type": "list", "field": field, "label": humanize(field)}, "Mixed arrays fall back to list to avoid misleading structure.")


def infer_instruction_for_field(
    field: str,
    value: Any,
    depth: int,
    analysis: list[dict[str, str]],
    *,
    nested: bool = False,
    carousel_max_items: int,
    table_min_items: int,
    table_max_columns: int,
) -> tuple[Instruction | None, str]:
    if is_scalar(value):
        return ({"type": "label", "field": field, "label": humanize(field)}, "Scalar values map directly to labels.")

    if is_sequence_value(value):
        return infer_array_instruction(
            field,
            list(value),
            depth,
            analysis,
            carousel_max_items=carousel_max_items,
            table_min_items=table_min_items,
            table_max_columns=table_max_columns,
        )

    if is_object(value):
        if depth <= 0:
            return ({"type": "label", "field": field, "label": humanize(field)}, "Max depth reached, so nested object is summarized as a label.")

        child_instructions, child_analysis = build_object_instructions(
            dict(value),
            depth=depth - 1,
            carousel_max_items=carousel_max_items,
            table_min_items=table_min_items,
            table_max_columns=table_max_columns,
        )
        analysis.extend(child_analysis)
        return (
            {
                "type": "card",
                "field": field,
                "label": humanize(field),
                "contents": child_instructions,
            },
            "Nested objects are best rendered as cards with child instructions.",
        )

    fallback_reason = "Unsupported values fall back to labels."
    if nested:
        fallback_reason = "Unsupported nested values fall back to labels."
    return ({"type": "label", "field": field, "label": humanize(field)}, fallback_reason)


def build_object_instructions(
    data: Mapping[str, Any],
    *,
    depth: int,
    carousel_max_items: int,
    table_min_items: int,
    table_max_columns: int,
) -> tuple[list[Instruction], list[dict[str, str]]]:
    instructions: list[Instruction] = []
    analysis: list[dict[str, str]] = []

    for field, value in data.items():
        instruction, reason = infer_instruction_for_field(
            field,
            value,
            depth,
            analysis,
            carousel_max_items=carousel_max_items,
            table_min_items=table_min_items,
            table_max_columns=table_max_columns,
        )
        if instruction is None:
            continue

        instructions.append(instruction)
        analysis.append({"field": field, "component": instruction["type"], "reason": reason})

    return instructions, analysis


def suggest_instructions(
    data: dict[str, JsonValue],
    *,
    carousel_max_items: int = DEFAULT_CAROUSEL_MAX_ITEMS,
    table_min_items: int = DEFAULT_TABLE_MIN_ITEMS,
    table_max_columns: int = DEFAULT_TABLE_MAX_COLUMNS,
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("data must be an object at the top level")

    instructions, analysis = build_object_instructions(
        data,
        depth=max_depth,
        carousel_max_items=carousel_max_items,
        table_min_items=table_min_items,
        table_max_columns=table_max_columns,
    )

    notes = [
        "Primitive values become label instructions.",
        "Arrays of primitive values become list instructions.",
        "Small arrays of objects prefer carousel, medium arrays prefer accordion.",
        "Large, flat arrays of objects prefer table.",
        "Nested objects become card instructions with inferred child contents.",
    ]

    return {
        "instruction": instructions,
        "analysis": analysis,
        "notes": notes,
    }
