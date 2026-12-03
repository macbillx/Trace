#!/usr/bin/env python3
"""
Omnivore API log scraper.

Reads Omnivore export files and outputs normalized log entries.
Designed to work with files rather than API calls.
"""

import json
import os
import re
from datetime import datetime, timezone
from typing import List, Dict


def parse_omnivore_json(filepath: str) -> List[Dict]:
    """Parse an Omnivore export JSON file and return normalized log entries."""
    entries = []

    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # Handle various Omnivore JSON export formats
    records = data.get('entries', data.get('entries', data))

    if isinstance(records, list):
        for record in records:
            entry = {
                "id": record.get('id', record.get('ID', '')),
                "source": "omnivore",
                "timestamp": parse_omnivore_timestamp(record.get('createdAt', record.get('created_at', record.get('timestamp', '')))),
                "level": map_omnivore_severity(record.get('status', record.get('STATUS', 'info'))),
                "component": record.get('method', record.get('method', record.get('endpoint', 'unknown'))),
                "message": record.get('error', record.get('ERROR', record.get('message', ''))),
                "stack_trace": record.get('stackTrace', record.get('stack_trace', '')),
                "url": record.get('url', record.get('URL', '')),
                "metadata": {
                    "omnivore": {
                        "method": record.get('method', ''),
                        "path": record.get('path', ''),
                        "statusCode": record.get('statusCode', record.get('status_code', '')),
                        "responseTime": record.get('responseTime', record.get('response_time', '')),
                    }
                }
            }
            entries.append(entry)

    return entries


def parse_omnivore_timestamp(ts_str: str) -> str:
    """Parse Omnivore timestamp to ISO-8601."""
    if not ts_str:
        return datetime.now(timezone.utc).isoformat()

    ts_str = ts_str.strip()

    # Try common Omnivore/ISO formats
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


def map_omnivore_severity(status: str) -> str:
    """Map Omnivore status to our levels."""
    status = str(status).lower()
    mapping = {
        '5': 'error',       # 5xx server errors
        '4': 'error',       # 4xx client errors (often treated as errors)
        '400': 'error',
        '401': 'error',
        '403': 'error',
        '404': 'warn',
        '500': 'error',
        '502': 'error',
        '503': 'error',
        '504': 'error',
        'success': 'info',
        'info': 'info',
    }

    # Check by prefix
    if status.startswith('5'):
        return 'error'
    elif status.startswith('4'):
        return 'warn' if status in ['404'] else 'error'
    else:
        return mapping.get(status, 'info')


def scrape_omnivore(export_dir: str = "omnivore-exports") -> List[Dict]:
    """Scrape all Omnivore export files from a directory."""
    all_entries = []

    if not os.path.exists(export_dir):
        print(f"Directory not found: {export_dir}")
        return all_entries

    for filename in os.listdir(export_dir):
        filepath = os.path.join(export_dir, filename)

        if filename.endswith('.json'):
            entries = parse_omnivore_json(filepath)
            all_entries.extend(entries)
            print(f"Parsed {len(entries)} entries from {filename}")
        else:
            print(f"Skipping {filename} (not .json)")

    return all_entries


if __name__ == "__main__":
    import sys
    export_dir = sys.argv[1] if len(sys.argv) > 1 else "omnivore-exports"
    entries = scrape_omnivore(export_dir)

    # Output normalized entries
    output_dir = "unified-logs"
    os.makedirs(output_dir, exist_ok=True)

    for i, entry in enumerate(entries):
        filename = f"{entry['id']}_{i}.json"
        filepath = os.path.join(output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(entry, f, indent=2, default=str)
        print(f"Wrote {filepath}")