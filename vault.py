"""Encrypted storage for passwords. No user interface code in here."""
import base64
import json
import os
import secrets
import string
import tempfile
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

FORMAT = "password-vault-1"
MIN_MASTER_LENGTH = 10
SYMBOLS = "!@#$%^&*"


class VaultError(Exception):
    """The vault cannot be opened: wrong master password or damaged file."""


def _derive_key(master: str, salt: bytes) -> bytes:
    # About 128 MB of memory per guess, which slows down guessing on GPUs.
    # The cost is fixed by FORMAT and never read from the file.
    return Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(master.encode("utf-8"))


def generate_password(length: int = 16) -> str:
    """Random password with at least one character of every kind."""
    groups = [string.ascii_lowercase, string.ascii_uppercase, string.digits, SYMBOLS]
    if length < len(groups):
        raise ValueError("Password is too short")
    alphabet = "".join(groups)
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if all(any(c in group for c in password) for group in groups):
            return password


class Vault:
    """
    Entries are kept in memory and written as one AES-256-GCM encrypted file.
    Use Vault.create() or Vault.open(), not the constructor.
    """

    def __init__(self, path: Path, key: bytes, salt: bytes, entries: dict):
        self.path = path
        self._key = key
        self._salt = salt
        self.entries = entries

    @classmethod
    def create(cls, path, master: str) -> "Vault":
        path = Path(path)
        if path.exists():
            raise FileExistsError(path)
        _check_master(master)
        salt = os.urandom(16)
        vault = cls(path, _derive_key(master, salt), salt, {})
        vault._save({})
        return vault

    @classmethod
    def open(cls, path, master: str) -> "Vault":
        path = Path(path)
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if document["format"] != FORMAT:
                raise VaultError("Unknown vault format")
            salt, nonce, data = (
                base64.b64decode(document[k], validate=True) for k in ("salt", "nonce", "data"))
            key = _derive_key(master, salt)
            plain = AESGCM(key).decrypt(nonce, data, FORMAT.encode() + salt)
            return cls(path, key, salt, json.loads(plain))
        except (InvalidTag, ValueError, KeyError, TypeError) as error:
            raise VaultError("Wrong master password or damaged file") from error

    def add(self, site: str, user: str, password: str) -> str:
        if not (site and user and password):
            raise ValueError("All fields are required")
        entry_id = uuid.uuid4().hex
        self._save({**self.entries,
                    entry_id: {"site": site, "user": user, "password": password}})
        return entry_id

    def delete(self, entry_id: str):
        self._save({k: v for k, v in self.entries.items() if k != entry_id})

    def change_master(self, master: str):
        _check_master(master)
        salt = os.urandom(16)
        self._save(self.entries, _derive_key(master, salt), salt)

    def import_plain(self, path) -> int:
        """Import the unencrypted file of the first version of this program."""
        old = json.loads(Path(path).read_text(encoding="utf-8"))
        new = {}
        try:
            for site, info in old.items():
                new[uuid.uuid4().hex] = {
                    "site": str(site), "user": str(info["user"]), "password": str(info["password"])}
        except (AttributeError, KeyError, TypeError) as error:
            raise ValueError("Not a password file") from error
        self._save({**self.entries, **new})
        return len(new)

    def _save(self, entries: dict, key: bytes = None, salt: bytes = None):
        """
        Write to a temporary file and swap it in, so a crash or a full disk
        never leaves a half-written vault. Memory changes only on success.
        """
        key, salt = key or self._key, salt or self._salt
        nonce = os.urandom(12)
        plain = json.dumps(entries, ensure_ascii=False).encode("utf-8")
        data = AESGCM(key).encrypt(nonce, plain, FORMAT.encode() + salt)
        document = {"format": FORMAT}
        for name, value in (("salt", salt), ("nonce", nonce), ("data", data)):
            document[name] = base64.b64encode(value).decode("ascii")

        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(document, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self.path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        self.entries, self._key, self._salt = entries, key, salt


def _check_master(master: str):
    if len(master) < MIN_MASTER_LENGTH:
        raise ValueError(f"Master password needs at least {MIN_MASTER_LENGTH} characters")
