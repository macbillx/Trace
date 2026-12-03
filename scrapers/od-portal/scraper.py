#!/usr/bin/env python3
"""
OD portal log scraper.

Reads OD portal log files and outputs normalized log entries.
Designed to work with files/exports rather than API calls.
"""

import json
import os
import re
from datetime import datetime, timezone
from typing import List, Dict


def parse_od_portal_json(filepath: str) -> List[Dict]:
    """Parse an OD portal export JSON file and return normalized log entries."""
    entries = []

    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # Handle various OD portal JSON export formats
    records = data.get('logs', data.get('entries', data.get('LogEntries', data)))

    if isinstance(records, list):
        for record in records:
            entry = {
                "id": record.get('id', record.get('ID', record.get('logId', ''))),
                "source": "od-portal",
                "timestamp": parse_od_portal_timestamp(record.get('timestamp', record.get('Timestamp', record.get('createdAt', '')))),
                "level": map_od_portal_severity(record.get('severity', record.get('Severity', record.get('level', 'info')))),
                "component": record.get('component', record.get('Component', record.get('module', 'unknown'))),
                "message": record.get('message', record.get('Message', record.get('error', ''))),
                "stack_trace": record.get('stackTrace', record.get('StackTrace', record.get('stack_trace', ''))),
                "url": record.get('url', record.get('URL', '')),
                "metadata": {
                    "od-portal": {
                        "portalId": record.get('portalId', ''),
                        "userId": record.get('userId', ''),
                        "sessionId": record.get('sessionId', ''),
                    }
                }
            }
            entries.append(entry)

    return entries


def parse_od_portal_timestamp(ts_str: str) -> str:
    """Parse OD portal timestamp to ISO-8601."""
    if not ts_str:
        return datetime.now(timezone.utc).isoformat()

    ts_str = ts_str.strip()

    # Try common formats
    for fmt in ['%Y-%m-%dT%H:%M:%S.%fZ', '%Y-%m-%dT%H:%M:%SZ', '%Y-%m-%dT%H:%M:%S', '%s']:
        try:
            if fmt == '%s':
                dt = datetime.fromtimestamp(int(ts_str))
                return dt.replace(tzinfo=timezone.utc).isoformat()
            dt = datetime.strptime(ts_str, fmt)
            return dt.replace(tzinfo=timezone.utc).isoformat()
        except (ValueError, TypeError):
            continue

    return ts_str


def map_od_portal_severity(level: str) -> str:
    """Map OD portal severity to our levels."""
    level = str(level).lower()
    mapping = {
        'critical': 'error',
        'error': 'error',
        'warn': 'warn',
        'warning': 'warn',
        'info': 'info',
        'debug': 'debug',
    }
    return mapping.get(level, 'info')


def scrape_od_portal(export_dir: str = "od-portal-exports") -> List[Dict]:
    """Scrape all OD portal export files from a directory."""
    all_entries = []

    if not os.path.exists(export_dir):
        print(f"Directory not found: {export_dir}")
        return all_entries

    for filename in os.listdir(export_dir):
        filepath = os.path.join(export_dir, filename)

        if filename.endswith('.json'):
            entries = parse_od_portal_json(filepath)
            all_entries.extend(entries)
            print(f"Parsed {len(entries)} entries from {filename}")
        else:
            print(f"Skipping {filename} (not .json)")

    return all_entries


if __name__ == "__main__":
    import sys
    export_dir = sys.argv[1] if len(sys.argv) > 1 else "od-portal-exports"
    entries = scrape_od_portal(export_dir)

    # Output normalized entries
    output_dir = "unified-logs"
    os.makedirs(output_dir, exist_ok=True)

    for i, entry in enumerate(entries):
        filename = f"{entry['id']}_{i}.json"
        filepath = os.path.join(output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(entry, f, indent=2, default=str)
        print(f"Wrote {filepath}")