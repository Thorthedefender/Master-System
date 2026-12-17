"""PR37-036: explicitly granted, bounded, redacted Master state export.

One inspection lane per envelope. No import, backup, write authority, raw state,
or credential reuse. A SHA-256 digest detects corruption, not authenticity.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3

from services.system.msc_master_inspection import (
    _LANES, MAX_LIMIT, MAX_OFFSET, inspect_status, parse_inspection_query)
from services.system.msc_master_ownership import OwnershipError

EXPORT_PATH = "/api/master/state-export"
SCHEMA = "MSC-MASTER-STATE-EXPORT-1.0"
GRANTS_ENV = "MSC_MASTER_STATE_EXPORT_GRANTS"
MAX_BYTES = 65536
_HEX = re.compile(r"[a-f0-9]{64}\Z")


def authorize(header, lane, *, environ=None):
    """Dedicated bearer digest grants; malformed policy fails closed in full."""
    try:
        if (type(header) is not str or not header.startswith("Bearer ")
                or not 32 <= len(header[7:]) <= 512 or not header[7:].isascii()
                or any(ord(ch) < 33 or ord(ch) > 126 for ch in header[7:])):
            raise ValueError()
        env = os.environ if environ is None else environ
        raw = env.get(GRANTS_ENV, "[]")
        if type(raw) is not str or len(raw) > 32768:
            raise ValueError()
        grants = json.loads(raw, object_pairs_hook=_unique_object)
        if type(grants) is not list or len(grants) > 64:
            raise ValueError()
        token_hash = hashlib.sha256(header[7:].encode("ascii")).hexdigest()
        seen, matches = set(), []
        for grant in grants:
            if type(grant) is not dict or set(grant) != {"token_sha256","lanes"}:
                raise ValueError()
            digest, lanes = grant["token_sha256"], grant["lanes"]
            if (type(digest) is not str or not _HEX.fullmatch(digest) or digest in seen
                    or type(lanes) is not list or not lanes or len(lanes) > len(_LANES)
                    or any(type(item) is not str or item not in _LANES for item in lanes)
                    or len(set(lanes)) != len(lanes)):
                raise ValueError()
            seen.add(digest)
            if hmac.compare_digest(digest, token_hash):
                matches.append(lanes)
        if len(matches) != 1 or lane not in matches[0]:
            raise ValueError()
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise PermissionError("state_export_denied") from None


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_export_key")
        result[key] = value
    return result


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _digest(payload):
    return hashlib.sha256(_canonical(payload)).hexdigest()


def create_export(path, header, query="", *, environ=None):
    # Validate and authorize before touching the owned database.
    lane, _, _ = parse_inspection_query(query)
    authorize(header, lane, environ=environ)
    result = inspect_status(path, query)
    manifest = {
        "scope": "master.db/redacted-status",
        "lane": lane,
        "fields": _LANES[lane][1].split(","),
        "limit": result["limit"], "offset": result["offset"],
        "count": result["count"], "total_count": result["total_count"],
        "next_offset": result["next_offset"], "has_more": result["has_more"],
        "pagination_ceiling_reached": result["pagination_ceiling_reached"],
        "snapshot_scope": "single_request", "cross_page_snapshot": False,
        "redacted": True, "read_only": True,
        "import_supported": False, "grants_authority": False,
    }
    payload = {"schema": SCHEMA, "manifest": manifest, "items": result["items"]}
    envelope = {**payload, "integrity": {"algorithm": "sha256", "digest": _digest(payload),
                                        "authenticity_verified": False}}
    # Same strict parser is used by consumers; reject malformed native results.
    return validate_export(serialize_export(envelope))


def serialize_export(envelope):
    data = _canonical(envelope)
    if len(data) > MAX_BYTES:
        raise ValueError("export_size_exceeded")
    return data


def validate_export(data):
    """Pure validation/round-trip only. No path, DB, network or write operation."""
    try:
        if type(data) is not bytes or not 1 <= len(data) <= MAX_BYTES:
            raise ValueError()
        envelope = json.loads(data.decode("ascii"), object_pairs_hook=_unique_object,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if type(envelope) is not dict or set(envelope) != {"schema","manifest","items","integrity"}:
            raise ValueError()
        if envelope["schema"] != SCHEMA:
            raise ValueError()
        m, items, integrity = envelope["manifest"], envelope["items"], envelope["integrity"]
        fixed = {"scope":"master.db/redacted-status","snapshot_scope":"single_request",
                 "cross_page_snapshot":False,"redacted":True,"read_only":True,
                 "import_supported":False,"grants_authority":False}
        if (type(m) is not dict or set(m) != set(fixed) | {"lane","fields","limit","offset",
                "count","total_count","next_offset","has_more","pagination_ceiling_reached"}
                or any(type(m[k]) is not type(v) or m[k] != v for k,v in fixed.items())):
            raise ValueError()
        lane = m["lane"]
        if type(lane) is not str or lane not in _LANES:
            raise ValueError()
        fields, vocab = _LANES[lane][1].split(","), _LANES[lane][3]
        if m["fields"] != fields or type(items) is not list:
            raise ValueError()
        for key, low, high in (("limit",1,MAX_LIMIT),("offset",0,MAX_OFFSET),
                               ("count",0,MAX_LIMIT),("total_count",0,2**63-1)):
            if type(m[key]) is not int or not low <= m[key] <= high:
                raise ValueError()
        count, total, offset, limit = m["count"],m["total_count"],m["offset"],m["limit"]
        if count != len(items) or count != min(limit,max(0,total-offset)):
            raise ValueError()
        more = offset+count < total
        ceiling = more and offset+count > MAX_OFFSET
        next_offset = offset+count if more and not ceiling else None
        if (type(m["has_more"]) is not bool or m["has_more"] != more
                or type(m["pagination_ceiling_reached"]) is not bool
                or m["pagination_ceiling_reached"] != ceiling
                or type(m["next_offset"]) is not type(next_offset) or m["next_offset"] != next_offset):
            raise ValueError()
        for item in items:
            if type(item) is not dict or set(item) != set(fields):
                raise ValueError()
            if any(type(item[key]) is not str or item[key] not in (*allowed,"unknown")
                   for key,allowed in zip(fields,vocab)):
                raise ValueError()
        if (type(integrity) is not dict or set(integrity) != {"algorithm","digest","authenticity_verified"}
                or integrity["algorithm"] != "sha256" or integrity["authenticity_verified"] is not False
                or type(integrity["digest"]) is not str or not _HEX.fullmatch(integrity["digest"])):
            raise ValueError()
        payload = {key:envelope[key] for key in ("schema","manifest","items")}
        if not hmac.compare_digest(integrity["digest"],_digest(payload)):
            raise ValueError()
        return envelope
    except (ValueError, TypeError, KeyError, RecursionError, UnicodeError):
        raise ValueError("invalid_state_export") from None


def export_http(handler, path, query):
    try:
        # Duplicate Authorization headers cannot select an ambiguous grant.
        headers = handler.headers.get_all("Authorization", [])
        if len(headers) != 1:
            raise PermissionError("state_export_denied")
        result = create_export(path, headers[0], query)
        return handler.json(200,result)
    except PermissionError:
        return handler.json(403,{"ok":False,"error":"state_export_denied"})
    except ValueError:
        return handler.json(400,{"ok":False,"error":"invalid_state_export_request"})
    except (OSError, sqlite3.Error, OwnershipError):
        return handler.json(503,{"ok":False,"error":"state_export_unavailable"})
