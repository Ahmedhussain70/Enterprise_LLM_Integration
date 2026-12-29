from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Any

from app.core.exceptions import AppError

SUPPORTED_PARAM_TYPES: frozenset[str] = frozenset(
    {"string", "integer", "number", "boolean", "date", "datetime", "array", "object"}
)
SUPPORTED_PARAM_LOCATIONS: frozenset[str] = frozenset({"query", "path", "body"})
_PARAM_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_PATH_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


def _infer_legacy_type(hint: Any) -> tuple[str, bool]:
    text = str(hint or "").strip().lower()
    required = "optional" not in text
    if "datetime" in text:
        return "datetime", required
    if "date" in text or "yyyy-mm-dd" in text:
        return "date", required
    if "bool" in text:
        return "boolean", required
    if "int" in text:
        return "integer", required
    if "float" in text or "number" in text:
        return "number", required
    if "array" in text or "list" in text:
        return "array", required
    if "object" in text or "dict" in text:
        return "object", required
    return "string", required


def normalize_parameter_defs(raw: Any) -> list[dict[str, Any]]:
    """
    Normalize endpoint parameter metadata into the canonical list[dict] format.
    Supports both the new canonical list and legacy dict formats for backward compatibility.
    """
    if raw is None or raw == "" or raw == {}:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []

    result: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            p_type = str(item.get("type") or "string").strip().lower()
            location = str(item.get("location") or "query").strip().lower()
            required = bool(item.get("required", False)) or location == "path"
            result.append(
                {
                    "name": name,
                    "type": p_type if p_type in SUPPORTED_PARAM_TYPES else "string",
                    "location": location if location in SUPPORTED_PARAM_LOCATIONS else "query",
                    "description": str(item.get("description") or "").strip(),
                    "required": required,
                    "default": item.get("default", None),
                    "validation": item.get("validation") if isinstance(item.get("validation"), dict) else {},
                }
            )
        return result

    if isinstance(raw, dict):
        # JSON Schema style: {"properties": {...}, "required": [...]}
        if isinstance(raw.get("properties"), dict):
            req_list = set(raw.get("required") or [])
            for name, spec in raw["properties"].items():
                if not isinstance(spec, dict):
                    continue
                p_type = str(spec.get("type") or "string").strip().lower()
                if p_type == "string" and spec.get("format") == "date":
                    p_type = "date"
                elif p_type == "string" and spec.get("format") == "date-time":
                    p_type = "datetime"
                result.append(
                    {
                        "name": str(name),
                        "type": p_type if p_type in SUPPORTED_PARAM_TYPES else "string",
                        "location": str(spec.get("location") or "query").strip().lower(),
                        "description": str(spec.get("description") or "").strip(),
                        "required": name in req_list,
                        "default": spec.get("default", None),
                        "validation": {
                            k: spec[k]
                            for k in ("min", "max", "enum", "pattern")
                            if k in spec
                        },
                    }
                )
            return result

        # Legacy hint map style: {"from": "YYYY-MM-DD", "categoryId": "optional int"}
        for name, hint in raw.items():
            p_type, required = _infer_legacy_type(hint)
            result.append(
                {
                    "name": str(name),
                    "type": p_type,
                    "location": "query",
                    "description": str(hint) if hint is not None else "",
                    "required": required,
                    "default": None,
                    "validation": {},
                }
            )
    return result


def validate_parameter_defs(defs: list[dict[str, Any]], *, path: str = "") -> list[dict[str, Any]]:
    """Validate parameter definitions themselves before storing or generating code."""
    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []
    path_placeholders = set(_PATH_PLACEHOLDER_RE.findall(path or ""))

    for item in defs:
        name = str(item.get("name") or "").strip()
        if not _PARAM_NAME_RE.match(name):
            raise AppError(
                f"Invalid parameter name '{name}'. Use letters, numbers, and underscores.",
                status_code=400,
                error_code="invalid_parameter_name",
            )
        if name in seen:
            raise AppError(
                f"Duplicate parameter name '{name}'.",
                status_code=400,
                error_code="duplicate_parameter_name",
            )
        seen.add(name)

        p_type = str(item.get("type") or "string").strip().lower()
        if p_type not in SUPPORTED_PARAM_TYPES:
            raise AppError(
                f"Unsupported parameter type '{p_type}' for '{name}'.",
                status_code=400,
                error_code="invalid_parameter_type",
            )

        location = str(item.get("location") or "query").strip().lower()
        if location not in SUPPORTED_PARAM_LOCATIONS:
            raise AppError(
                f"Unsupported parameter location '{location}' for '{name}'.",
                status_code=400,
                error_code="invalid_parameter_location",
            )
        if location == "path" and path and name not in path_placeholders:
            raise AppError(
                f"Path parameter '{name}' does not match any '{{{name}}}' placeholder in path '{path}'.",
                status_code=400,
                error_code="path_parameter_mismatch",
            )

        required = bool(item.get("required", False)) or location == "path"
        default = item.get("default", None)
        if default == "":
            default = None
        if default is not None:
            default = coerce_value(default, p_type, name=name)

        validation = item.get("validation") if isinstance(item.get("validation"), dict) else {}
        normalized.append(
            {
                "name": name,
                "type": p_type,
                "location": location,
                "description": str(item.get("description") or "").strip()[:300],
                "required": required,
                "default": default,
                "validation": validation,
            }
        )
    return normalized


def coerce_value(value: Any, p_type: str, *, name: str) -> Any:
    """Coerce scalar values (including LLM string-encoded scalars) and validate type."""
    if p_type == "string":
        if isinstance(value, (dict, list)):
            raise AppError(
                f"Invalid value for '{name}': expected string.",
                status_code=400,
                error_code="parameter_type_error",
            )
        return str(value)

    if p_type == "integer":
        if isinstance(value, bool):
            raise AppError(
                f"Invalid value for '{name}': expected integer.",
                status_code=400,
                error_code="parameter_type_error",
            )
        if isinstance(value, int):
            return value
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str):
            stripped = value.strip()
            if re.match(r"^-?\d+$", stripped):
                return int(stripped)
        raise AppError(
            f"Invalid value for '{name}': expected integer.",
            status_code=400,
            error_code="parameter_type_error",
        )

    if p_type == "number":
        if isinstance(value, bool):
            raise AppError(
                f"Invalid value for '{name}': expected number.",
                status_code=400,
                error_code="parameter_type_error",
            )
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError:
                pass
        raise AppError(
            f"Invalid value for '{name}': expected number.",
            status_code=400,
            error_code="parameter_type_error",
        )

    if p_type == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            lower = value.strip().lower()
            if lower in {"true", "1", "yes"}:
                return True
            if lower in {"false", "0", "no"}:
                return False
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        raise AppError(
            f"Invalid value for '{name}': expected boolean.",
            status_code=400,
            error_code="parameter_type_error",
        )

    if p_type == "date":
        text = str(value).strip()
        try:
            date.fromisoformat(text)
            return text
        except ValueError as exc:
            raise AppError(
                f"Invalid value for '{name}': expected ISO date (YYYY-MM-DD).",
                status_code=400,
                error_code="parameter_type_error",
            ) from exc

    if p_type == "datetime":
        text = str(value).strip()
        try:
            datetime.fromisoformat(text.replace("Z", "+00:00"))
            return text
        except ValueError as exc:
            raise AppError(
                f"Invalid value for '{name}': expected ISO-8601 datetime.",
                status_code=400,
                error_code="parameter_type_error",
            ) from exc

    if p_type == "array":
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                pass
        raise AppError(
            f"Invalid value for '{name}': expected array.",
            status_code=400,
            error_code="parameter_type_error",
        )

    if p_type == "object":
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
        raise AppError(
            f"Invalid value for '{name}': expected object.",
            status_code=400,
            error_code="parameter_type_error",
        )

    return value


def _check_constraints(value: Any, spec: dict[str, Any], name: str) -> None:
    rules = spec.get("validation") or {}
    if not isinstance(rules, dict):
        return
    enum_vals = rules.get("enum")
    if isinstance(enum_vals, list) and enum_vals and value not in enum_vals:
        raise AppError(
            f"Invalid value for '{name}': must be one of {enum_vals}.",
            status_code=400,
            error_code="parameter_constraint_error",
        )
    min_val = rules.get("min")
    if min_val is not None and isinstance(value, (int, float)) and value < min_val:
        raise AppError(
            f"Invalid value for '{name}': must be >= {min_val}.",
            status_code=400,
            error_code="parameter_constraint_error",
        )
    max_val = rules.get("max")
    if max_val is not None and isinstance(value, (int, float)) and value > max_val:
        raise AppError(
            f"Invalid value for '{name}': must be <= {max_val}.",
            status_code=400,
            error_code="parameter_constraint_error",
        )
    pattern = rules.get("pattern")
    if pattern and isinstance(value, str) and not re.search(str(pattern), value):
        raise AppError(
            f"Invalid value for '{name}': does not match required format.",
            status_code=400,
            error_code="parameter_constraint_error",
        )


def validate_and_split_parameters(
    param_defs: list[dict[str, Any]],
    *,
    raw_params: dict[str, Any] | None = None,
    raw_body: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """
    Validate, coerce, apply defaults, strip unexpected keys, and split inputs
    into {"path": ..., "query": ..., "body": ...}.
    """
    merged_input: dict[str, Any] = {}
    if raw_params:
        merged_input.update(raw_params)
    if raw_body and isinstance(raw_body, dict):
        for k, v in raw_body.items():
            merged_input.setdefault(k, v)

    out: dict[str, dict[str, Any]] = {"path": {}, "query": {}, "body": {}}
    missing: list[str] = []

    for spec in param_defs:
        name = spec["name"]
        p_type = spec["type"]
        location = spec["location"]
        required = bool(spec.get("required"))
        default = spec.get("default", None)

        raw_val = merged_input.get(name, None)
        if raw_val is None or raw_val == "":
            if default is not None:
                val = coerce_value(default, p_type, name=name)
            elif required:
                missing.append(name)
                continue
            else:
                continue
        else:
            val = coerce_value(raw_val, p_type, name=name)

        _check_constraints(val, spec, name)
        out[location][name] = val

    if missing:
        raise AppError(
            f"Missing required parameter(s): {', '.join(missing)}.",
            status_code=400,
            error_code="missing_required_parameter",
        )
    return out


def parameters_to_prompt_schema(raw: Any) -> dict[str, dict[str, Any]]:
    """Convert canonical parameter defs (or legacy dict) into an LLM-friendly parameter catalog."""
    defs = normalize_parameter_defs(raw)
    catalog: dict[str, dict[str, Any]] = {}
    for spec in defs:
        entry: dict[str, Any] = {
            "type": spec["type"],
            "location": spec["location"],
            "required": spec["required"],
        }
        if spec.get("description"):
            entry["description"] = spec["description"]
        if spec.get("default") is not None:
            entry["default"] = spec["default"]
        if spec.get("validation"):
            entry["validation"] = spec["validation"]
        catalog[spec["name"]] = entry
    return catalog
