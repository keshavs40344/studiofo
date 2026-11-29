"""Vactior database path compatibility tests."""

from pathlib import Path


def test_new_install_uses_vactior_database(tmp_path: Path, monkeypatch) -> None:
    import aevora_studio.core.paths as paths

    monkeypatch.setattr(paths, "VACTIOR_DB_PATH", tmp_path / "vactior_studio.db")
    monkeypatch.setattr(paths, "LEGACY_DB_PATHS", (
        tmp_path / "aevora_studio.db", tmp_path / "upsc_studio.db"
    ))
    assert paths._select_default_db_path() == tmp_path / "vactior_studio.db"


def test_existing_legacy_database_is_reused_in_place(tmp_path: Path, monkeypatch) -> None:
    import aevora_studio.core.paths as paths

    vactior = tmp_path / "vactior_studio.db"
    aevora = tmp_path / "aevora_studio.db"
    upsc = tmp_path / "upsc_studio.db"
    upsc.write_bytes(b"legacy database marker")
    monkeypatch.setattr(paths, "VACTIOR_DB_PATH", vactior)
    monkeypatch.setattr(paths, "LEGACY_DB_PATHS", (aevora, upsc))
    assert paths._select_default_db_path() == upsc
    assert upsc.read_bytes() == b"legacy database marker"
    assert not vactior.exists()
