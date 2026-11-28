import json

import pytest
from fastapi.testclient import TestClient

import conftest
from database import SessionLocal
from models import Library, LibraryRoot
from services.seed import seed_from_file

ROOTS = [
    "/media/tvshows",
    "/media/tvshows-volume1",
    "/media/tvshows1",
    "/media/tvshows2",
]


def _write_seed(tmp_path, roots=None):
    payload = {
        "libraries": [
            {
                "name": "TV Shows",
                "roots": ROOTS if roots is None else roots,
            }
        ]
    }
    path = tmp_path / "tv-shows.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


def _cleanup(db):
    library = db.query(Library).filter(Library.name == "TV Shows").one_or_none()
    if library is None:
        return
    db.query(LibraryRoot).filter(
        LibraryRoot.library_id == library.id
    ).delete(synchronize_session=False)
    db.delete(library)
    db.commit()


@pytest.fixture()
def db():
    session = SessionLocal()
    _cleanup(session)
    try:
        yield session
    finally:
        _cleanup(session)
        session.close()


def _roots_for(db, library_id):
    return [
        row.path
        for row in db.query(LibraryRoot)
        .filter(LibraryRoot.library_id == library_id)
        .all()
    ]


def test_seed_creates_library_and_roots(db, tmp_path):
    counts = seed_from_file(db, _write_seed(tmp_path))

    assert counts == {"libraries": 1, "roots": 4}
    libraries = db.query(Library).filter(Library.name == "TV Shows").all()
    assert len(libraries) == 1
    assert sorted(_roots_for(db, libraries[0].id)) == sorted(ROOTS)


def test_seed_is_idempotent(db, tmp_path):
    path = _write_seed(tmp_path)

    first = seed_from_file(db, path)
    second = seed_from_file(db, path)

    assert first == {"libraries": 1, "roots": 4}
    assert second == {"libraries": 0, "roots": 0}
    libraries = db.query(Library).filter(Library.name == "TV Shows").all()
    assert len(libraries) == 1
    assert len(_roots_for(db, libraries[0].id)) == 4
    assert sorted(_roots_for(db, libraries[0].id)) == sorted(ROOTS)


def test_seed_adds_only_missing_roots(db, tmp_path):
    library = Library(name="TV Shows")
    db.add(library)
    db.flush()
    db.add(LibraryRoot(library_id=library.id, path=ROOTS[0]))
    db.add(LibraryRoot(library_id=library.id, path=ROOTS[2]))
    db.commit()

    counts = seed_from_file(db, _write_seed(tmp_path))

    assert counts == {"libraries": 0, "roots": 2}
    roots = _roots_for(db, library.id)
    assert len(roots) == 4
    assert sorted(roots) == sorted(ROOTS)


def test_seed_missing_file_is_noop(db, tmp_path):
    missing = str(tmp_path / "does-not-exist.json")

    counts = seed_from_file(db, missing)

    assert counts == {"libraries": 0, "roots": 0}
    assert db.query(Library).filter(Library.name == "TV Shows").count() == 0


def test_seed_visible_via_api(db, tmp_path):
    seed_from_file(db, _write_seed(tmp_path))

    with TestClient(conftest.APP) as client:
        libraries = client.get("/api/v1/libraries")
        assert libraries.status_code == 200, libraries.text
        seeded = next(
            (item for item in libraries.json() if item["name"] == "TV Shows"),
            None,
        )
        assert seeded is not None

        roots = client.get(f"/api/v1/libraries/{seeded['id']}/roots")
        assert roots.status_code == 200, roots.text
        assert {item["path"] for item in roots.json()} == set(ROOTS)
