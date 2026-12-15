"""A software passkey for the tests: an ES256 key that answers WebAuthn registration and authentication options
like a browser plus authenticator would (``none`` attestation)."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

UP, UV, BE, BS, AT = 0x01, 0x04, 0x08, 0x10, 0x40


def _b64(b: bytes) -> str:
    return bytes_to_base64url(b)


class SoftAuthenticator:
    def __init__(self, rp_id: str = "testserver", origin: str = "http://testserver", *, synced: bool = False,
                 user_verified: bool = True):
        self.rp_id, self.origin = rp_id, origin
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = os.urandom(32)
        self.synced = synced
        self.user_verified = user_verified
        self.counter = 0
        self.user_handle: bytes | None = None

    @property
    def id(self) -> str:
        return _b64(self.credential_id)

    def _flags(self, extra: int = 0) -> int:
        f = UP | extra
        if self.user_verified:
            f |= UV
        if self.synced:
            f |= BE | BS
        return f

    def _cose_key(self) -> bytes:
        nums = self.key.public_key().public_numbers()
        return cbor2.dumps({1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")})

    def _client_data(self, kind: str, challenge: str, origin: str | None = None) -> bytes:
        return json.dumps({"type": kind, "challenge": challenge, "origin": origin or self.origin,
                           "crossOrigin": False}).encode()

    def register(self, options: dict[str, Any]) -> dict[str, Any]:
        """Answer PublicKeyCredentialCreationOptionsJSON."""
        self.user_handle = base64url_to_bytes(options["user"]["id"])
        auth_data = (hashlib.sha256(options["rp"]["id"].encode()).digest() + bytes([self._flags(AT)])
                     + self.counter.to_bytes(4, "big") + bytes(16) + len(self.credential_id).to_bytes(2, "big")
                     + self.credential_id + self._cose_key())
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {"id": self.id, "rawId": self.id, "type": "public-key", "authenticatorAttachment": "cross-platform",
                "response": {"clientDataJSON": _b64(self._client_data("webauthn.create", options["challenge"])),
                             "attestationObject": _b64(att), "transports": ["usb"]},
                "clientExtensionResults": {}}

    def sign(self, options: dict[str, Any], *, origin: str | None = None) -> dict[str, Any]:
        """Answer PublicKeyCredentialRequestOptionsJSON."""
        self.counter += 1
        auth_data = (hashlib.sha256(options["rpId"].encode()).digest() + bytes([self._flags()])
                     + self.counter.to_bytes(4, "big"))
        client_data = self._client_data("webauthn.get", options["challenge"], origin)
        sig = self.key.sign(auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": self.id, "rawId": self.id, "type": "public-key", "authenticatorAttachment": "cross-platform",
                "response": {"clientDataJSON": _b64(client_data), "authenticatorData": _b64(auth_data),
                             "signature": _b64(sig),
                             "userHandle": _b64(self.user_handle) if self.user_handle else None},
                "clientExtensionResults": {}}
