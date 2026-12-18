"""Verify the Blockchain IQ Signed Oracle locally (pure Python, no key, no RPC).

The paid ``GET /api/x402/v1/oracle/price/{symbol}`` ($0.03 USDC on Base) returns
a *signed claim*: an ECDSA signature over an EIP-712 digest plus two
post-quantum signatures over the same digest.  This module checks, offline:

1. binding  - ``digest == pq.digest`` and is 32 bytes.
2. ECDSA    - recover the signer from ``signature`` over the digest (eth_keys,
              already a dependency of eth-account) and compare with the
              published ``ecdsa.signer`` (and the report's own ``signer``).
3. ML-DSA-65        - FIPS 204 verify over the digest with context
                      ``reportContext`` ("BIQ Oracle report v1").
4. SLH-DSA-SHA2-128f - FIPS 205 verify over the digest with the same context.
5. freshness - ``report.observedAt <= now < report.expiresAt``.
6. price     - ``report.value / 10**decimals == priceUsd`` plus pinned
               symbol / feed / chain / verifier.

The two post-quantum checks need optional pure-Python packages::

    pip install -r requirements-oracle.txt     # dilithium-py, slh-dsa

Without them the ECDSA + binding + price + freshness checks still run, and
the PQ checks are reported as ``available: False`` rather than silently
passing.

The free ``GET /oracle/keys`` and ``GET /oracle/log/{YYYY-MM-DD}`` endpoints
supply the public keys and the daily transparency log (SHA-256 over that
UTC day's report digests, sorted and concatenated, signed with ``logContext``).
"""

from __future__ import annotations

import base64
import hashlib
from typing import Any, Iterable, Mapping, Sequence

ORACLE_SYMBOLS: tuple[str, ...] = ("WETH", "cbXRP", "cbBTC", "cbETH")
ORACLE_PRICE_USD = "$0.03"
ORACLE_PRICE_ATOMIC = "30000"
REPORT_CONTEXT = "BIQ Oracle report v1"
LOG_CONTEXT = "BIQ Oracle daily log v1"
EXPECTED_CHAIN_ID = 8453


def _unwrap(payload: Any) -> Mapping[str, Any]:
    """Accept either the bare ``data`` object or the ``{source, data}`` envelope."""
    if isinstance(payload, Mapping) and isinstance(payload.get("data"), Mapping) and "digest" not in payload:
        return payload["data"]
    if isinstance(payload, Mapping):
        return payload
    raise ValueError("oracle payload is not a JSON object")


def _b64(value: str) -> bytes:
    return base64.b64decode(value)


def _hex32(value: str) -> bytes:
    raw = bytes.fromhex(value[2:] if value.startswith("0x") else value)
    if len(raw) != 32:
        raise ValueError("expected a 32-byte hex value")
    return raw


def _lower(value: Any) -> str:
    return value.lower() if isinstance(value, str) else ""


def parse_oracle_keys(payload: Any) -> dict[str, Any]:
    """Normalise the free ``/oracle/keys`` body (``{data: ...}`` or bare)."""
    raw = _unwrap(payload) if isinstance(payload, Mapping) and "postQuantum" in (payload.get("data") or {}) else (
        payload["data"] if isinstance(payload, Mapping) and isinstance(payload.get("data"), Mapping) else payload
    )
    if not isinstance(raw, Mapping):
        raise ValueError("oracle keys: body is not an object")
    ecdsa = raw.get("ecdsa") if isinstance(raw.get("ecdsa"), Mapping) else {}
    pq = raw.get("postQuantum") if isinstance(raw.get("postQuantum"), Mapping) else {}
    keys = []
    for entry in pq.get("keys") or []:
        if isinstance(entry, Mapping):
            keys.append({
                "alg": entry.get("alg", ""),
                "keyId": entry.get("keyId", ""),
                "publicKey": entry.get("publicKey", ""),
            })
    return {
        "scheme": raw.get("scheme", ""),
        "network": raw.get("network", ""),
        "chainId": raw.get("chainId", 0),
        "verifier": raw.get("verifier", ""),
        "ecdsa": {"alg": ecdsa.get("alg", ""), "signer": ecdsa.get("signer", "")},
        "postQuantum": {
            "scheme": pq.get("scheme", ""),
            "keys": keys,
            "reportContext": pq.get("reportContext", ""),
            "logContext": pq.get("logContext", ""),
        },
    }


def recover_ecdsa_signer(digest_hex: str, signature_hex: str) -> str:
    """Recover the checksummed Ethereum address that signed the raw digest.

    Uses ``eth_keys`` (installed with ``eth-account``, already a dependency).
    The signature is a 65-byte ``r || s || v`` hex string; ``v`` may be 0/1 or
    27/28.
    """
    from eth_keys.datatypes import Signature
    from eth_utils import keccak, to_checksum_address

    digest = _hex32(digest_hex)
    sig_hex = signature_hex[2:] if signature_hex.startswith("0x") else signature_hex
    sig = bytes.fromhex(sig_hex)
    if len(sig) != 65:
        raise ValueError("ecdsa signature must be 65 bytes")
    v = sig[64]
    parity = v - 27 if v >= 27 else v
    if parity not in (0, 1):
        raise ValueError("ecdsa signature has an invalid v byte")
    signature = Signature(vrs=(parity, int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:64], "big")))
    public_key = signature.recover_public_key_from_msg_hash(digest)
    return to_checksum_address(keccak(public_key.to_bytes())[-20:])


def verify_ml_dsa_65(digest: bytes, signature_b64: str, public_key_b64: str, context: str) -> tuple[bool, str | None]:
    """FIPS 204 ML-DSA-65 verify over ``digest`` with ``context``. Optional ``dilithium-py``."""
    try:
        from dilithium_py.ml_dsa import ML_DSA_65
    except ImportError:  # optional dependency
        return False, "unavailable: pip install -r requirements-oracle.txt (dilithium-py)"
    try:
        ok = ML_DSA_65.verify(_b64(public_key_b64), digest, _b64(signature_b64), context.encode("utf-8"))
        return bool(ok), None
    except Exception as exc:  # malformed signature/key must fail closed
        return False, f"{type(exc).__name__}: {exc}"


def verify_slh_dsa_sha2_128f(digest: bytes, signature_b64: str, public_key_b64: str, context: str) -> tuple[bool, str | None]:
    """FIPS 205 SLH-DSA-SHA2-128f verify over ``digest`` with ``context``. Optional ``slh-dsa``.

    The published key is the 32-byte pair ``(pkSeed[16] || pkRoot[16])`` and the
    message is the FIPS 205 pure-message encoding ``0x00 || len(ctx) || ctx || digest``.
    """
    try:
        from slhdsa.lowlevel import slhdsa as _lowlevel
        from slhdsa.parameters import sha2_128f as _params
    except ImportError:  # optional dependency
        return False, "unavailable: pip install -r requirements-oracle.txt (slh-dsa)"
    try:
        pk = _b64(public_key_b64)
        if len(pk) != 32:
            raise ValueError("SLH-DSA-SHA2-128f public key must be 32 bytes")
        ctx = context.encode("utf-8")
        message = b"\x00" + bytes([len(ctx)]) + ctx + digest
        ok = _lowlevel.verify(message, _b64(signature_b64), (pk[:16], pk[16:]), _params)
        return bool(ok), None
    except Exception as exc:  # malformed signature/key must fail closed
        return False, f"{type(exc).__name__}: {exc}"


_PQ_VERIFIERS = {
    "ML-DSA-65": verify_ml_dsa_65,
    "SLH-DSA-SHA2-128f": verify_slh_dsa_sha2_128f,
}


def _verify_pq_set(
    signatures: Sequence[Mapping[str, Any]],
    digest: bytes,
    keys: Mapping[str, Any],
    context: str,
) -> tuple[list[dict[str, Any]], bool]:
    results: list[dict[str, Any]] = []
    catalog = keys.get("postQuantum", {}).get("keys", [])
    for sig in signatures:
        alg = str(sig.get("alg", ""))
        key_id = str(sig.get("keyId", ""))
        key = next((k for k in catalog if k.get("keyId") == key_id and k.get("alg") == alg), None)
        if key is None:
            results.append({"alg": alg, "keyId": key_id, "knownKey": False, "verified": False, "error": "keyId not in published key set"})
            continue
        verifier = _PQ_VERIFIERS.get(alg)
        if verifier is None:
            results.append({"alg": alg, "keyId": key_id, "knownKey": True, "verified": False, "error": "unsupported algorithm"})
            continue
        ok, err = verifier(digest, str(sig.get("signature", "")), str(key.get("publicKey", "")), context)
        item = {"alg": alg, "keyId": key_id, "knownKey": True, "verified": ok}
        if err:
            item["error"] = err
        results.append(item)
    algs = {r["alg"] for r in results if r["verified"]}
    all_ok = "ML-DSA-65" in algs and "SLH-DSA-SHA2-128f" in algs and all(r["verified"] for r in results)
    return results, all_ok


def _parse_meta(meta: Any) -> dict[str, Any]:
    if isinstance(meta, Mapping):
        return dict(meta)
    if isinstance(meta, str):
        try:
            import json

            parsed = json.loads(meta)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _unix(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def verify_oracle_report(
    payload: Any,
    keys: Mapping[str, Any],
    *,
    now: int | None = None,
    max_age_seconds: int | None = None,
) -> dict[str, Any]:
    """Verify a paid ``/oracle/price/{symbol}`` body locally. Returns a verdict dict."""
    import time as _time

    failures: list[str] = []
    raw = _unwrap(payload) if isinstance(payload, Mapping) and isinstance(payload.get("data"), Mapping) and "digest" not in payload else payload
    if not isinstance(raw, Mapping):
        raise ValueError("oracle report is not a JSON object")
    rep = raw.get("report") if isinstance(raw.get("report"), Mapping) else {}
    pq = raw.get("pq") if isinstance(raw.get("pq"), Mapping) else {}
    meta = _parse_meta(raw.get("meta"))
    check_obj = raw.get("check") if isinstance(raw.get("check"), Mapping) else {}
    digest_hex = raw.get("digest") if isinstance(raw.get("digest"), str) else None
    pq_digest = pq.get("digest") if isinstance(pq.get("digest"), str) else None

    digest_binding = False
    digest: bytes | None = None
    try:
        if digest_hex and pq_digest and _lower(digest_hex) == _lower(pq_digest):
            digest = _hex32(digest_hex)
            digest_binding = True
    except ValueError:
        digest_binding = False
    if not digest_binding:
        failures.append("digest binding: report.digest and pq.digest differ or are not 32 bytes")

    context = pq.get("context") if isinstance(pq.get("context"), str) else ""
    expected_ctx = keys.get("postQuantum", {}).get("reportContext", "")
    context_matches = context == expected_ctx
    if not context_matches:
        failures.append(f"pq.context {context!r} != reportContext {expected_ctx!r}")

    # --- ECDSA signer recovery ------------------------------------------------
    recovered: str | None = None
    ecdsa_matches = False
    signature = raw.get("signature") if isinstance(raw.get("signature"), str) else ""
    if digest_hex and signature:
        try:
            recovered = recover_ecdsa_signer(digest_hex, signature)
            signer = keys.get("ecdsa", {}).get("signer", "")
            ecdsa_matches = _lower(recovered) == _lower(signer) and _lower(raw.get("signer")) == _lower(signer)
        except Exception as exc:
            failures.append(f"ecdsa recovery failed: {type(exc).__name__}: {exc}")
    else:
        failures.append("ecdsa signature missing")
    if recovered and not ecdsa_matches:
        failures.append(f"ecdsa signer {recovered} does not match published signer {keys.get('ecdsa', {}).get('signer')}")

    # --- post-quantum set -----------------------------------------------------
    pq_results: list[dict[str, Any]] = []
    pq_all = False
    if digest is not None and isinstance(pq.get("signatures"), Sequence) and not isinstance(pq.get("signatures"), (str, bytes)):
        sigs = [s for s in pq["signatures"] if isinstance(s, Mapping)]
        pq_results, pq_all = _verify_pq_set(sigs, digest, keys, expected_ctx)
        for r in pq_results:
            if not r["verified"]:
                failures.append(f"{r['alg']} signature failed ({r.get('error') or 'verify returned false'})")
        if not pq_all:
            failures.append("post-quantum set incomplete: need valid ML-DSA-65 and SLH-DSA-SHA2-128f")
    else:
        failures.append("pq.signatures missing or digest invalid")

    # --- price consistency ----------------------------------------------------
    try:
        value = int(rep.get("value")) if isinstance(rep.get("value"), (str, int)) else None
        decimals = int(rep.get("decimals")) if isinstance(rep.get("decimals"), (str, int)) else None
        price_usd = float(raw.get("priceUsd")) if raw.get("priceUsd") is not None else float("nan")
        value_matches = value is not None and decimals is not None and 0 <= decimals <= 30 and abs(value / 10**decimals - price_usd) <= 1e-9
    except Exception:
        value_matches = False
        price_usd = float("nan")
    if not value_matches:
        failures.append("report.value / 10**decimals does not equal priceUsd")

    # --- network pinning ------------------------------------------------------
    network_pinned = (
        keys.get("chainId") == EXPECTED_CHAIN_ID
        and keys.get("network") == "base"
        and raw.get("chainId") == EXPECTED_CHAIN_ID
        and raw.get("network") == "base"
        and _lower(raw.get("verifier")) == _lower(keys.get("verifier"))
        and bool(keys.get("verifier"))
    )
    if not network_pinned:
        failures.append("network/verifier fields do not match the pinned Base mainnet keys")

    # --- freshness ------------------------------------------------------------
    current = int(now if now is not None else _time.time())
    observed_at = _unix(rep.get("observedAt"))
    expires_at = _unix(rep.get("expiresAt"))
    freshness = "unknown"
    if observed_at is not None and expires_at is not None:
        if current >= expires_at:
            freshness = "expired"
        elif current < observed_at:
            freshness = "not-yet-valid"
        elif max_age_seconds is not None and current - observed_at > max_age_seconds:
            freshness = "expired"
        else:
            freshness = "fresh"
    if freshness != "fresh":
        failures.append(f"freshness: {freshness} (now={current}, observedAt={observed_at}, expiresAt={expires_at})")

    verified = digest_binding and context_matches and ecdsa_matches and pq_all and value_matches and network_pinned and freshness == "fresh"
    return {
        "verified": verified,
        "scheme": keys.get("postQuantum", {}).get("scheme") or keys.get("scheme", ""),
        "digest": digest_hex,
        "symbol": raw.get("symbol"),
        "feed": raw.get("feed"),
        "priceUsd": None if price_usd != price_usd else price_usd,
        "observedAt": observed_at,
        "expiresAt": expires_at,
        "ageSeconds": None if observed_at is None else current - observed_at,
        "grade": meta.get("grade"),
        "decision": check_obj.get("decision"),
        "checks": {
            "digestBinding": digest_binding,
            "contextMatches": context_matches,
            "ecdsaSignerRecovered": recovered,
            "ecdsaSignerMatches": ecdsa_matches,
            "postQuantum": pq_results,
            "postQuantumAllVerified": pq_all,
            "valueMatchesPrice": value_matches,
            "freshness": freshness,
            "networkPinned": network_pinned,
        },
        "failures": failures,
    }


def daily_log_root(digests: Iterable[str]) -> str:
    """root = SHA-256 over the day's report digests, sorted and concatenated (32 bytes each)."""
    parts = sorted(_hex32(d) for d in digests)
    if not parts:
        raise ValueError("a daily log needs at least one report digest")
    return "0x" + hashlib.sha256(b"".join(parts)).hexdigest()


def verify_daily_log(payload: Any, keys: Mapping[str, Any]) -> dict[str, Any]:
    """Verify the free ``/oracle/log/{YYYY-MM-DD}`` body: recompute the root + both PQ signatures."""
    failures: list[str] = []
    raw = payload.get("data") if isinstance(payload, Mapping) and isinstance(payload.get("data"), Mapping) else payload
    if not isinstance(raw, Mapping):
        raise ValueError("daily log payload is not a JSON object")
    reports = [r for r in (raw.get("reports") or []) if isinstance(r, Mapping)]
    root_sigs = raw.get("rootSignatures") if isinstance(raw.get("rootSignatures"), Mapping) else {}
    published = raw.get("root") if isinstance(raw.get("root"), str) else None

    root_computed: str | None = None
    root_matches = False
    try:
        digests = [str(r.get("digest", "")) for r in reports]
        root_computed = daily_log_root(digests)
        root_matches = published is not None and _lower(root_computed) == _lower(published)
        if not root_matches:
            failures.append(f"log root mismatch: computed {root_computed}, published {published}")
    except ValueError as exc:
        failures.append(f"log root: {exc}")

    sig_digest = root_sigs.get("digest") if isinstance(root_sigs.get("digest"), str) else None
    digest_binding = bool(sig_digest and published and _lower(sig_digest) == _lower(published))
    if not digest_binding:
        failures.append("rootSignatures.digest != log.root")

    context = root_sigs.get("context") if isinstance(root_sigs.get("context"), str) else ""
    expected_ctx = keys.get("postQuantum", {}).get("logContext", "")
    context_matches = context == expected_ctx
    if not context_matches:
        failures.append(f"rootSignatures.context {context!r} != logContext {expected_ctx!r}")

    pq_results: list[dict[str, Any]] = []
    pq_all = False
    try:
        if sig_digest:
            digest = _hex32(sig_digest)
            sigs = [s for s in (root_sigs.get("signatures") or []) if isinstance(s, Mapping)]
            pq_results, pq_all = _verify_pq_set(sigs, digest, keys, expected_ctx)
            for r in pq_results:
                if not r["verified"]:
                    failures.append(f"log {r['alg']} signature failed ({r.get('error') or 'verify returned false'})")
    except ValueError as exc:
        failures.append(f"rootSignatures.digest malformed: {exc}")

    verified = root_matches and digest_binding and context_matches and pq_all
    return {
        "verified": verified,
        "day": raw.get("day"),
        "complete": raw.get("complete"),
        "count": raw.get("count", len(reports)),
        "rootComputed": root_computed,
        "rootPublished": published,
        "rootMatches": root_matches,
        "digestBinding": digest_binding,
        "contextMatches": context_matches,
        "postQuantum": pq_results,
        "postQuantumAllVerified": pq_all,
        "failures": failures,
    }


def fetch_oracle_keys(session: Any = None, *, base_url: str = "https://www.blockchainiq.co/api/x402/v1", timeout: float = 30.0) -> dict[str, Any]:
    """Free GET /oracle/keys -> parsed key set (no payment, no key)."""
    import requests

    getter = session or requests
    response = getter.get(f"{base_url.rstrip('/')}/oracle/keys", timeout=timeout)
    response.raise_for_status()
    return parse_oracle_keys(response.json())


def fetch_daily_log(day: str, session: Any = None, *, base_url: str = "https://www.blockchainiq.co/api/x402/v1", timeout: float = 30.0) -> dict[str, Any]:
    """Free GET /oracle/log/{YYYY-MM-DD} -> the raw log body."""
    import requests

    if len(day) != 10 or day[4] != "-" or day[7] != "-" or not (day[:4] + day[5:7] + day[8:]).isdigit():
        raise ValueError("day must be YYYY-MM-DD (UTC)")
    getter = session or requests
    response = getter.get(f"{base_url.rstrip('/')}/oracle/log/{day}", timeout=timeout)
    response.raise_for_status()
    return response.json()
