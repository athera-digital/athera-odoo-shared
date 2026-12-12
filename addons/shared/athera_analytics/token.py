"""Signed tokens between Odoo and Athera Analytics.

Must stay identical to athera-analytics `apps/api/app/odoo_token.py`.

    ait1.<payload_b64url>.<sig_b64url>   (same format as athera_insight)

- payload = canonical JSON (sort_keys, separators "," ":", ensure_ascii=True), base64url without "=" padding.
- sig = HMAC-SHA256(key, ASCII("ait1." + payload_b64url)), base64url without padding.
- key = the ASCII bytes of the hex string as stored (not hex-decoded), at least 64 hex characters.
- every token has v=1, aud, iss, tenant, iat, exp (= iat + 60), jti.

Two directions, one key per database:
- SSO (Odoo -> Analytics): aud "athera-analytics", iss "odoo"; + sub, login, name, cids, role.
- Request (Analytics -> Odoo): aud "odoo", iss "athera-analytics"; + op, args.

Pure functions (no ORM) so a fixed test vector covers the format on both sides.
"""

import base64
import binascii
import hashlib
import hmac
import json
import re

PREFIX = "ait1"
TTL_SECONDS = 60
SKEW_SECONDS = 30
MAX_TOKEN = 8000
_KEY_RE = re.compile(r"[0-9a-fA-F]{64,}")
_TENANT_RE = re.compile(r"[a-z][a-z0-9]{1,29}")
_JTI_RE = re.compile(r"[0-9a-f]{32}")


class TokenError(ValueError):
    pass


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64url(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def is_valid_key(key):
    return isinstance(key, str) and bool(_KEY_RE.fullmatch(key))


def is_valid_tenant(tenant):
    return isinstance(tenant, str) and bool(_TENANT_RE.fullmatch(tenant))


def _sig(key, signing_input):
    return hmac.new(key.encode("ascii"), signing_input.encode("ascii"), hashlib.sha256).digest()


def sign(key, aud, iss, tenant, claims, now, jti):
    if not is_valid_key(key):
        raise TokenError("invalid key")
    if not is_valid_tenant(tenant):
        raise TokenError("invalid tenant")
    payload = {
        **claims,
        "v": 1,
        "aud": aud,
        "iss": iss,
        "tenant": tenant,
        "iat": int(now),
        "exp": int(now) + TTL_SECONDS,
        "jti": jti,
    }
    body = b64url(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii"))
    signing_input = f"{PREFIX}.{body}"
    return f"{signing_input}.{b64url(_sig(key, signing_input))}"


def verify(key, token, aud, iss, tenant, now):
    """Return the claims of a valid token, else raise TokenError (no detail for the caller)."""
    if not (is_valid_key(key) and is_valid_tenant(tenant)):
        raise TokenError("not configured")
    if not isinstance(token, str) or len(token) > MAX_TOKEN or token.count(".") != 2:
        raise TokenError("format")
    prefix, body, sig = token.split(".")
    if prefix != PREFIX:
        raise TokenError("format")
    try:
        given = _unb64url(sig)
        claims = json.loads(_unb64url(body))
    except (binascii.Error, ValueError):
        raise TokenError("format") from None
    if not hmac.compare_digest(given, _sig(key, f"{prefix}.{body}")):
        raise TokenError("signature")
    if not isinstance(claims, dict):
        raise TokenError("format")
    if (claims.get("v"), claims.get("aud"), claims.get("iss"), claims.get("tenant")) != (1, aud, iss, tenant):
        raise TokenError("claims")
    iat, exp = claims.get("iat"), claims.get("exp")
    if not (isinstance(iat, int) and isinstance(exp, int) and exp - iat == TTL_SECONDS):
        raise TokenError("claims")
    if iat > now + SKEW_SECONDS or exp < now - SKEW_SECONDS:
        raise TokenError("expired")
    if not (isinstance(claims.get("jti"), str) and _JTI_RE.fullmatch(claims["jti"])):
        raise TokenError("claims")
    return claims
