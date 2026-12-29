"""Offline v1 display prototype for separate, synthetic JSON input."""

import json

# ECMAScript trim characters. Python str.strip() treats BOM and NEL differently.
_BLANK = ("\t\n\v\f\r \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
          "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")


def _fits(value, limit):
    return (isinstance(value, str) and len(value) <= limit
            and len(value.encode("utf-16-le", "surrogatepass")) <= 2 * limit)


def _literal(value, limit):
    return _fits(value, limit) and bool(value.strip(_BLANK))


def _vector(values, limit):
    return (isinstance(values, list) and 1 <= len(values) <= limit
            and all(_literal(value, 256) for value in values))


def _valid(data):
    if not isinstance(data, dict):
        return False
    version = data.get("version")
    if type(version) not in (int, float) or version != 1:
        return False

    kind = data.get("type")
    if kind == "Text":
        return len(data) == 3 and _literal(data.get("text"), 2048)
    if kind == "List":
        return len(data) == 3 and _vector(data.get("items"), 20)
    if kind == "Table" and len(data) == 4:
        columns, rows = data.get("columns"), data.get("rows")
        return (_vector(columns, 6) and isinstance(rows, list) and 1 <= len(rows) <= 20
                and all(_vector(row, 6) and len(row) == len(columns) for row in rows))
    return False


def _reject_constant(token):
    # json.loads otherwise allows NaN and Infinity, even in overwritten fields.
    raise ValueError(token)


def readonly_display(source: str | None, plain_text: str) -> dict | str:
    """Return a validated display object or the entire untouched original string."""
    if not _fits(source, 8192):
        return plain_text
    try:
        data = json.loads(source, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return plain_text
    return data if _valid(data) else plain_text
