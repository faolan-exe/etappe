"""Von den automatischen Backups bleiben je Anlass die letzten zehn. Von Hand angelegte löscht Etappe nie."""
import sqlite3
from pathlib import Path

import pytest

import db


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "etappe.db")
    db.migrate()
    (tmp_path / "backups").mkdir()
    return tmp_path / "backups"


def fill(folder, suffix, count, year=2026):
    paths = [folder / f"etappe-{year}-01-{number:02}-120000{suffix}.db" for number in range(1, count + 1)]
    for path in paths:
        path.write_text("alt")
    return paths


def backup(suffix=""):
    connection = db.connect()
    path = db.write_backup(connection, suffix)
    connection.close()
    return path


def names(paths):
    return sorted(path.name for path in paths)


@pytest.mark.parametrize("suffix", ["-import", "-schema-3"])
@pytest.mark.parametrize(("old", "dropped"), [(0, 0), (8, 0), (9, 0), (10, 1), (15, 6)])
def test_die_letzten_zehn_bleiben(folder, suffix, old, dropped):
    paths = fill(folder, suffix, old)
    new = backup(suffix)
    assert names(folder.iterdir()) == names([*paths[dropped:], new])


def test_alle_schemaversionen_zaehlen_zusammen(folder):
    oldest, *rest = fill(folder, "-schema-9", 5)
    newer = fill(folder, "-schema-10", 5, 2027)
    new = backup("-schema-11")
    assert names(folder.iterdir()) == names([*rest, *newer, new])
    assert not oldest.exists()


def test_importe_und_migrationen_verdraengen_sich_nicht(folder):
    imports = fill(folder, "-import", 10)
    fill(folder, "-schema-3", 10)
    backup("-schema-3")
    assert all(path.exists() for path in imports)


def test_von_hand_angelegte_und_fremde_dateien_bleiben(folder):
    manual = fill(folder, "", 15)
    others = [folder / name for name in ("etappe-import.db", "vor-import.db", "etappe-2020-01-01-120000-import.db.gz",
                                         "etappe-2020-01-01-120000-import.part", "etappe-2020-01-01-wichtig-import.db")]
    for path in others:
        path.write_text("fremd")
    fill(folder, "-import", 15)
    backup("-import")
    backup()
    assert all(path.exists() for path in [*manual, *others])


def test_von_hand_raeumt_nichts_auf(folder):
    paths = fill(folder, "-import", 15)
    backup()
    assert all(path.exists() for path in paths)


def test_das_neue_bleibt_auch_wenn_die_uhr_zurueckgestellt_wurde(folder):
    fill(folder, "-import", 12, 2099)
    new = backup("-import")
    assert new.exists()
    assert len(list(folder.iterdir())) == 10


def test_gescheitertes_backup_loescht_nichts(folder, monkeypatch):
    paths = fill(folder, "-import", 15)
    monkeypatch.setattr(db.Path, "rename", lambda *_: (_ for _ in ()).throw(OSError("kein Platz")))
    with pytest.raises(OSError, match="kein Platz"):
        backup("-import")
    assert names(folder.iterdir()) == names(paths)


def test_laesst_sich_ein_altes_nicht_loeschen_gilt_das_neue_trotzdem(folder, monkeypatch):
    fill(folder, "-import", 11)
    unlink = Path.unlink

    def locked(path, **options):
        if path.suffix == ".db":
            raise PermissionError("gesperrt")
        unlink(path, **options)

    monkeypatch.setattr(db.Path, "unlink", locked)
    assert backup("-import").exists()


def test_dauerhaft_gescheiterte_migration_fuellt_das_volume_nicht(folder, monkeypatch):
    fill(folder, "-schema-1", 9)
    monkeypatch.setattr(db, "MIGRATIONS", [*db.MIGRATIONS, "INSERT INTO fehlt VALUES (1);"])
    for _ in range(3):
        with pytest.raises(sqlite3.OperationalError, match="fehlt"):
            db.migrate()
    assert len(list(folder.iterdir())) == 10
