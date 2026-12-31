import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import vault as module
from vault import Vault, VaultError, generate_password

MASTER = "correct horse"


@pytest.fixture
def path(tmp_path):
    return tmp_path / "folder" / "vault.json"


def test_entries_survive_reopening_and_are_not_readable(path):
    vault = Vault.create(path, MASTER)
    vault.add("Пример", "ali", " 0042 ")
    vault.add("Пример", "second account", "x")
    raw = path.read_text(encoding="utf-8")
    assert "ali" not in raw and "0042" not in raw and "Пример" not in raw
    entries = Vault.open(path, MASTER).entries.values()
    assert [(e["user"], e["password"]) for e in entries] == [("ali", " 0042 "), ("second account", "x")]


def test_wrong_password_and_damage_are_reported_without_touching_the_file(path):
    Vault.create(path, MASTER).add("a", "b", "c")
    original = path.read_bytes()
    with pytest.raises(VaultError):
        Vault.open(path, MASTER + "x")
    document = json.loads(original)
    flipped = ("B" if document["data"][0] == "A" else "A") + document["data"][1:]
    for broken in ("", "{}", "[]", original[:-20].decode(), json.dumps({**document, "data": flipped})):
        path.write_text(broken)
        with pytest.raises(VaultError):
            Vault.open(path, MASTER)
        assert path.read_text() == broken
    path.write_bytes(original)
    assert len(Vault.open(path, MASTER).entries) == 1


def test_existing_vault_is_never_overwritten(path):
    Vault.create(path, MASTER)
    with pytest.raises(FileExistsError):
        Vault.create(path, MASTER)


def test_failed_save_keeps_the_old_data(path, monkeypatch):
    vault = Vault.create(path, MASTER)
    vault.add("a", "b", "c")

    def fail(*_args):
        raise OSError("disk full")
    monkeypatch.setattr(module.os, "replace", fail)
    with pytest.raises(OSError):
        vault.add("d", "e", "f")
    assert len(vault.entries) == 1
    assert [p.name for p in path.parent.iterdir()] == ["vault.json"]
    assert len(Vault.open(path, MASTER).entries) == 1


def test_nonce_changes_on_every_save(path):
    vault = Vault.create(path, MASTER)
    nonces = {json.loads(path.read_text())["nonce"]}
    for _ in range(5):
        vault._save(vault.entries)
        nonces.add(json.loads(path.read_text())["nonce"])
    assert len(nonces) == 6


def test_change_master_and_delete(path):
    vault = Vault.create(path, MASTER)
    entry = vault.add("a", "b", "c")
    vault.change_master("another password")
    with pytest.raises(VaultError):
        Vault.open(path, MASTER)
    vault.delete(entry)
    assert Vault.open(path, "another password").entries == {}


def test_short_master_is_refused(path):
    with pytest.raises(ValueError):
        Vault.create(path, "short")
    assert not path.exists()


def test_import_of_the_old_file(path, tmp_path):
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"Google": {"user": "u", "password": "p"}}), encoding="utf-8")
    vault = Vault.create(path, MASTER)
    assert vault.import_plain(old) == 1
    for wrong in ("[]", '{"a": 1}', '{"a": {}}', "x"):
        old.write_text(wrong)
        with pytest.raises(ValueError):
            vault.import_plain(old)
    assert len(vault.entries) == 1


def test_generated_passwords():
    passwords = {generate_password() for _ in range(200)}
    assert len(passwords) == 200
    for password in passwords:
        assert len(password) == 16
        assert any(c.isdigit() for c in password) and any(c.isupper() for c in password)
        assert any(c in module.SYMBOLS for c in password)
