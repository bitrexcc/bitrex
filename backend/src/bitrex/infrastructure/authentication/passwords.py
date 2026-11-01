"""Argon2id password hashing behind ``IPasswordHasher``.

Parameters are recorded inside the encoded hash, so a parameters change is detected by
``needs_rehash`` and applied on the next successful login. Plaintext passwords never leave this module.
"""

from __future__ import annotations

from argon2 import PasswordHasher as Argon2Hasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

#: A fixed password hashed once at import, used to keep login timing uniform for unknown emails.
DUMMY_PASSWORD = "bitrex-dummy-password-not-a-real-credential"


class Argon2PasswordHasher:
    def __init__(self) -> None:
        self._hasher = Argon2Hasher(
            time_cost=2,
            memory_cost=65536,
            parallelism=4,
            hash_len=32,
            salt_len=16,
        )
        self._dummy_hash = self._hasher.hash(DUMMY_PASSWORD)

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(password_hash)
        except InvalidHashError:
            return True

    def hash_dummy(self) -> str:
        return self._dummy_hash
