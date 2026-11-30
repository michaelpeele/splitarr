import json
from typing import Any

from sqlalchemy.orm import Session

from models import Setting


def get_setting(db: Session, key: str, default: Any = None) -> Any:
    """
    Read a setting value.

    The UI stores values as {"value": ...} because the PUT endpoint takes an
    object. Unwrap that shape here so backend services see the real value.
    """
    row = db.get(Setting, key)
    if not row:
        return default
    try:
        value = json.loads(row.value)
    except (TypeError, json.JSONDecodeError):
        return row.value
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


def set_setting(db: Session, key: str, value: Any) -> None:
    """Write a setting in the same {"value": ...} shape the PUT route uses."""
    row = db.get(Setting, key)
    serialized = json.dumps({"value": value})
    if row is None:
        db.add(Setting(key=key, value=serialized))
    else:
        row.value = serialized
    db.commit()
