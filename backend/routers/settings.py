from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import Setting
import json

router = APIRouter()


@router.get("")
def get_all_settings(db: Session = Depends(get_db)):
    rows = db.query(Setting).all()
    result = {}
    for r in rows:
        try:
            result[r.key] = json.loads(r.value)
        except json.JSONDecodeError:
            result[r.key] = r.value
    return result


@router.get("/{key}")
def get_setting(key: str, db: Session = Depends(get_db)):
    row = db.get(Setting, key)
    if not row:
        raise HTTPException(status_code=404, detail="Setting not found")
    try:
        return {row.key: json.loads(row.value)}
    except json.JSONDecodeError:
        return {row.key: row.value}


@router.put("/{key}")
def update_setting(key: str, value: dict, db: Session = Depends(get_db)):
    row = db.get(Setting, key)
    serialized = json.dumps(value)
    if not row:
        row = Setting(key=key, value=serialized)
        db.add(row)
    else:
        row.value = serialized
    db.commit()
    return {key: value}
