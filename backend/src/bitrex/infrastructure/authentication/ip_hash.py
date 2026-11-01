"""Privacy-preserving IP hashing for session metadata."""

from __future__ import annotations

import hashlib


class IpHasher:
    def __init__(self, secret: str) -> None:
        self._secret = secret.encode("utf-8")

    def hash_ip(self, ip_address: str | None) -> str | None:
        if not ip_address:
            return None
        digest = hashlib.sha256(self._secret + ip_address.encode("utf-8")).hexdigest()
        return digest[:32]
