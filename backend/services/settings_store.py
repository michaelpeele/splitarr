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
