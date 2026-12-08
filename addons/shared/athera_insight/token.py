"""SSO token Odoo -> Athera Insight. Must stay identical to the verifier in athera-insight `apps/web/src/lib/sso.ts`.

    ait1.<payload_b64url>.<sig_b64url>

- payload = canonical JSON (sort_keys, separators "," ":", ensure_ascii=True), base64url without "=" padding.
- sig = HMAC-SHA256(key, ASCII("ait1." + payload_b64url)), base64url without padding.
- key = the ASCII bytes of the hex string as stored (not hex-decoded), at least 64 hex characters.
- claims: v, aud, iss, tenant, sub (user id), name, cids (allowed company ids), iat, exp (= iat + 60), jti.
  No login or email (data minimisation).

Pure functions (no ORM) so a fixed test vector covers the format on both sides.
"""

import base64
import hashlib
import hmac
import json
import re

PREFIX = "ait1"
AUDIENCE = "athera-insight"
ISSUER = "odoo"
TTL_SECONDS = 60
MAX_NAME = 64
MAX_CIDS = 32
_KEY_RE = re.compile(r"[0-9a-fA-F]{64,}")
_TENANT_RE = re.compile(r"[a-z][a-z0-9]{1,29}")


def b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def is_valid_key(key):
    return isinstance(key, str) and bool(_KEY_RE.fullmatch(key))


def is_valid_tenant(tenant):
    return isinstance(tenant, str) and bool(_TENANT_RE.fullmatch(tenant))


def build_token(key, tenant, uid, name, cids, now, jti):
    if not is_valid_key(key):
        raise ValueError("invalid key")
    if not is_valid_tenant(tenant):
        raise ValueError("invalid tenant")
    cids = sorted({int(c) for c in cids})
    if not 1 <= len(cids) <= MAX_CIDS:
        raise ValueError("invalid cids")
    payload = {
        "v": 1,
        "aud": AUDIENCE,
        "iss": ISSUER,
        "tenant": tenant,
        "sub": int(uid),
        "name": " ".join(str(name or "").split())[:MAX_NAME],
        "cids": cids,
        "iat": int(now),
        "exp": int(now) + TTL_SECONDS,
        "jti": jti,
    }
    body = b64url(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii"))
    signing_input = f"{PREFIX}.{body}"
    sig = hmac.new(key.encode("ascii"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{b64url(sig)}"
