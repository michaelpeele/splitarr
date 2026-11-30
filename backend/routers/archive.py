"""Pre-split original archive: what is kept, and when it expires."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from schemas import ArchivedFileOut, ArchivePurgeOut
from services import archive

router = APIRouter()


@router.get("", response_model=list[ArchivedFileOut])
def list_archive(db: Session = Depends(get_db)):
    return [ArchivedFileOut(**row) for row in archive.list_archived(db)]


@router.post("/purge", response_model=ArchivePurgeOut)
def purge_archive(db: Session = Depends(get_db)):
    """Delete archived originals past the retention window now."""
    removed = archive.purge_expired(db)
    return ArchivePurgeOut(
        deleted=len(removed), remaining=len(archive.list_archived(db))
    )
