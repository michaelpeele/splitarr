import json
import os

from models import Library, LibraryRoot


def seed_from_file(db, path) -> dict:
    """Apply library seed data from ``path`` once, idempotently."""
    counts = {"libraries": 0, "roots": 0}
    if not path:
        return counts

    path = str(path).strip()
    if not path or not os.path.exists(path):
        return counts

    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)

    try:
        for spec in payload.get("libraries", []) or []:
            name = str(spec.get("name", "")).strip()
            if not name:
                continue

            library = (
                db.query(Library).filter(Library.name == name).one_or_none()
            )
            if library is None:
                library = Library(name=name)
                db.add(library)
                db.flush()
                counts["libraries"] += 1

            existing = (
                db.query(LibraryRoot)
                .filter(LibraryRoot.library_id == library.id)
                .all()
            )
            seen_roots = {row.path for row in existing}
            for raw_root in spec.get("roots", []) or []:
                root_path = str(raw_root).strip()
                if not root_path or root_path in seen_roots:
                    continue
                db.add(LibraryRoot(library_id=library.id, path=root_path))
                seen_roots.add(root_path)
                counts["roots"] += 1

        db.commit()
    except Exception:
        db.rollback()
        raise

    return counts
