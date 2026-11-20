from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from services.frames import frame_path

router = APIRouter()


@router.get("/{token}")
def serve_frame(token: str):
    path = frame_path(token)
    if not path:
        raise HTTPException(status_code=404, detail="Frame not found")
    return FileResponse(path, media_type="image/jpeg")
