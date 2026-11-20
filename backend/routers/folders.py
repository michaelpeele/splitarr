from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import WatchedFolder
from schemas import WatchedFolderCreate, WatchedFolderOut
from services.watcher import refresh_watchers

router = APIRouter()


@router.get("", response_model=list[WatchedFolderOut])
def list_folders(db: Session = Depends(get_db)):
    return db.query(WatchedFolder).all()


@router.post("", response_model=WatchedFolderOut)
def add_folder(folder: WatchedFolderCreate, db: Session = Depends(get_db)):
    existing = db.query(WatchedFolder).filter(WatchedFolder.path == folder.path).first()
    if existing:
        raise HTTPException(status_code=400, detail="Folder already exists")
    new_folder = WatchedFolder(**folder.model_dump())
    db.add(new_folder)
    db.commit()
    db.refresh(new_folder)
    refresh_watchers(db)
    return new_folder


@router.delete("/{folder_id}")
def delete_folder(folder_id: int, db: Session = Depends(get_db)):
    folder = db.get(WatchedFolder, folder_id)
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    db.delete(folder)
    db.commit()
    refresh_watchers(db)
    return {"status": "deleted"}


@router.put("/{folder_id}")
def update_folder(folder_id: int, updates: WatchedFolderCreate, db: Session = Depends(get_db)):
    folder = db.get(WatchedFolder, folder_id)
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    folder.path = updates.path
    folder.recursive = updates.recursive
    folder.enabled = updates.enabled
    db.commit()
    db.refresh(folder)
    refresh_watchers(db)
    return folder
