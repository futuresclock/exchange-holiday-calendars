#!/usr/bin/env python3
"""Capture only the explicitly listed public Markets Open files, byte for byte."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://marketsopen.today"
PUBLIC_FILES = (
    "data/china-exchange-holidays-2026.json",
    "data/china-exchange-holidays-2026.csv",
    "data/exchange-holidays-2027.json",
    "data/exchange-holidays-2027.csv",
    "data/exchange-holidays-2028.json",
    "data/exchange-holidays-2028.csv",
    "data/daily-calendars-2026.json",
    "data/daily-calendars-2026.csv",
    "data/daily-calendars-2026.manifest.json",
    "data/daily-calendar.schema.json",
    "data/calendar-fact-changes.json",
    "data/calendar-verification-cases.json",
)
SOURCE_FILES = PUBLIC_FILES + ("openapi.json",)

# Derived from apps/mo-billing and ops/billing at MO commit 8644117.
# See README: public calendar revisions are allowed; subscriber alerts are not.
# Normalize snake_case/camelCase/hyphens to catch equivalent spellings.
FORBIDDEN_KEYS = frozenset({
    "principal_id", "customer_id", "subscription_id", "paid_until",
    "key_hash", "key_id", "api_key", "download_key", "access_token",
    "refresh_token", "signing_secret", "webhook_secret", "webhook_url",
    "key_hmac_secret", "stripe_live_restricted_key", "stripe_restricted_key",
    "stripe_live_webhook_secret", "stripe_webhook_secret",
    "checkout_session_id", "entitlement", "entitlements",
    "billing_accounts", "billing_events", "pro_snapshots", "pro_events",
    "pro_webhooks", "pro_deliveries", "pro_usage", "pro_cursor",
    "alerts", "recent_alerts", "webhooks", "deliveries",
})
FORBIDDEN_VALUES = frozenset({"scheduled_reminder", "official_notice_detected", "data_changed"})


def normalized(key):
    return re.sub(r"[^a-z0-9]", "", key.lower())


NORMALIZED_FORBIDDEN_KEYS = frozenset(map(normalized, FORBIDDEN_KEYS))


def assert_public(value, path):
    """Reject private fields recursively instead of stripping or altering facts."""
    if isinstance(value, dict):
        for key, child in value.items():
            if normalized(key) in NORMALIZED_FORBIDDEN_KEYS:
                raise ValueError(f"{path}/{key}: forbidden paid/private field")
            assert_public(child, f"{path}/{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            assert_public(child, f"{path}[{i}]")
    elif isinstance(value, str) and value in FORBIDDEN_VALUES:
        raise ValueError(f"{path}: forbidden Pro alert kind")


def reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def decode_json(raw):
    return json.loads(raw.decode("utf-8-sig"), parse_constant=reject_constant,
                      object_pairs_hook=unique_keys)


def validate(name, raw):
    if name.endswith(".json"):
        value = decode_json(raw)
        if not isinstance(value, (dict, list)):
            raise ValueError(f"{name}: expected a JSON object or array")
        assert_public(value, name)
        if name == "openapi.json" and not (
            isinstance(value, dict) and str(value.get("openapi", "")).startswith("3.")
            and isinstance(value.get("paths"), dict)
        ):
            raise ValueError("openapi.json: expected the live OpenAPI 3 contract")
    else:
        text = raw.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError(f"{name}: NUL in CSV")
        rows = csv.reader(io.StringIO(text, newline=""), strict=True)
        header = next(rows, None)
        if (not header or len(header) < 2 or any(not key.strip() for key in header)
                or len(set(header)) != len(header)):
            raise ValueError(f"{name}: missing/invalid CSV header")
        assert_public(dict.fromkeys(header), name)
        for line, row in enumerate(rows, 2):
            if len(row) != len(header):
                raise ValueError(f"{name}:{line}: CSV column count mismatch")
            assert_public(row, f"{name}:{line}")
            for cell in row:
                if cell.lstrip().startswith(("{", "[")):
                    try:
                        nested = decode_json(cell.encode("utf-8"))
                    except ValueError:
                        continue  # Free text is allowed in CSV cells.
                    assert_public(nested, f"{name}:{line}")


def fetch_bytes(name):
    # No credentials, account routes, dynamic discovery or other hosts.
    if name not in SOURCE_FILES:
        raise ValueError(f"Not a public allowlisted file: {name}")
    url = f"{BASE_URL}/{name}"
    request = Request(url, headers={
        "Accept": "application/json" if name.endswith(".json") else "text/csv",
        "User-Agent": "exchange-holiday-calendars/1.0 (+https://marketsopen.today/about)",
        "Accept-Encoding": "identity",
    })
    with urlopen(request, timeout=60) as response:
        if response.status != 200:
            raise ValueError(f"{name}: HTTP {response.status}, expected 200")
        if response.geturl() != url:
            raise ValueError(f"{name}: redirect is not an approved dataset source")
        return response.read()


def refresh(root=ROOT, fetch=None, now=None):
    fetch = fetch or fetch_bytes
    outputs = {}
    records = []
    # All network and format/boundary checks finish before the first write.
    for name in SOURCE_FILES:
        raw = fetch(name)
        validate(name, raw)
        outputs[name] = raw
        records.append({"path": name, "sha256": hashlib.sha256(raw).hexdigest(),
                        "bytes": len(raw), "source_url": f"{BASE_URL}/{name}",
                        "fetched_at": now or datetime.now(timezone.utc).isoformat()})
        print(f"Validated {name}: {len(raw)} bytes {records[-1]['sha256']}")

    changed = [name for name, raw in outputs.items()
               if not (root / name).is_file() or (root / name).read_bytes() != raw]
    manifest_path = root / "data/manifest.json"
    previous = None
    if manifest_path.is_file():
        try:
            previous = decode_json(manifest_path.read_bytes())
        except ValueError:
            pass
    # Keep the time of the stored capture if all bytes and manifest facts match.
    # A fresh successful check must not create a timestamp-only weekly release.
    facts = lambda rows: [{k: v for k, v in row.items() if k != "fetched_at"}
                          for row in rows]
    valid_previous = (
        isinstance(previous, dict) and previous.get("format") == "mo-public-snapshot-v1"
        and isinstance(previous.get("files"), list)
        and all(isinstance(row, dict) and isinstance(row.get("fetched_at"), str)
                for row in previous["files"])
        and facts(previous["files"]) == facts(records)
    )
    if not changed and valid_previous:
        print("No changes; no files written. No commit, tag or release needed.")
        return False

    manifest = {"format": "mo-public-snapshot-v1", "files": records}
    outputs["data/manifest.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    for name, raw in outputs.items():
        path = root / name
        if path.is_file() and path.read_bytes() == raw:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        print(f"Updated {name}")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        refresh()
    except (OSError, ValueError, csv.Error) as error:
        print(f"Update failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
