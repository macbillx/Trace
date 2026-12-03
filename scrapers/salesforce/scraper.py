#!/usr/bin/env python3
"""
Salesforce ticket export scraper.

Reads Salesforce export files (CSV/JSON) and outputs normalized log entries.
Designed to work with files/exports rather than API calls.
"""

import json
import csv
import os
import re
from datetime import datetime, timezone
from typing import List, Dict, Optional


def parse_salesforce_csv(filepath: str) -> List[Dict]:
    """Parse a Salesforce CSV export and return normalized log entries."""
    entries = []

    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            entry = {
                "id": row.get('Id', row.get('id', '')),
                "source": "salesforce",
                "timestamp": parse_salesforce_timestamp(row.get('CreatedDate', row.get('createdDate', ''))),
                "level": map_salesforce_severity(row.get('Severity', row.get('severity', 'INFO'))),
                "component": row.get('Product', row.get('product', 'unknown')),
                "message": row.get('Message', row.get('message', '')),
                "stack_trace": row.get('StackTrace', row.get('stackTrace', '')),
                "url": f"https://login.salesforce.com/{row.get('Id', '')}" if row.get('Id') else None,
                "metadata": {
                    "salesforce": {
                        "accountId": row.get('AccountId', ''),
                        "caseNumber": row.get('CaseNumber', ''),
                        "errorCode": row.get('ErrorCode', ''),
                    }
                }
            }
            entries.append(entry)

    return entries


def parse_salesforce_json(filepath: str) -> List[Dict]:
    """Parse a Salesforce JSON export and return normalized log entries."""
    entries = []

    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # Handle various Salesforce JSON export formats
    records = data.get('records', data.get('Record', data))

    if isinstance(records, list):
        for record in records:
            entry = {
                "id": record.get('Id', record.get('id', '')),
                "source": "salesforce",
                "timestamp": parse_salesforce_timestamp(record.get('CreatedDate', record.get('createdDate', ''))),
                "level": map_salesforce_severity(record.get('Severity', record.get('severity', 'INFO'))),
                "component": record.get('Product', record.get('product', 'unknown')),
                "message": record.get('Message', record.get('message', '')),
                "stack_trace": record.get('StackTrace', record.get('stackTrace', '')),
                "url": f"https://login.salesforce.com/{record.get('Id', '')}" if record.get('Id') else None,
                "metadata": {
                    "salesforce": {
                        "accountId": record.get('AccountId', ''),
                        "caseNumber": record.get('CaseNumber', ''),
                        "errorCode": record.get('ErrorCode', ''),
                    }
                }
            }
            entries.append(entry)

    return entries


def parse_salesforce_timestamp(ts_str: str) -> str:
    """Parse Salesforce timestamp to ISO-8601."""
    if not ts_str:
        return datetime.now(timezone.utc).isoformat()

    # Salesforce timestamps can be in various formats
    ts_str = ts_str.strip()

    # Try parsing common Salesforce formats
    for fmt in ['%Y-%m-%dT%H:%M:%S.%fZ', '%Y-%m-%dT%H:%M:%SZ', '%Y-%m-%dT%H:%M:%S']:
        try:
            dt = datetime.strptime(ts_str, fmt)
            return dt.replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue

    # If no format matches, return as-is
    return ts_str


def map_salesforce_severity(sev: str) -> str:
    """Map Salesforce severity to our levels."""
    sev = sev.upper()
    mapping = {
        'CRITICAL': 'error',
        'ERROR': 'error',
        'WARNING': 'warn',
        'INFO': 'info',
        'DEBUG': 'debug',
    }
    return mapping.get(sev, 'info')


def scrape_salesforce(export_dir: str = "salesforce-exports") -> List[Dict]:
    """Scrape all Salesforce export files from a directory."""
    all_entries = []

    if not os.path.exists(export_dir):
        print(f"Directory not found: {export_dir}")
        return all_entries

    for filename in os.listdir(export_dir):
        filepath = os.path.join(export_dir, filename)

        if filename.endswith('.csv'):
            entries = parse_salesforce_csv(filepath)
            all_entries.extend(entries)
            print(f"Parsed {len(entries)} entries from {filename} (CSV)")
        elif filename.endswith('.json'):
            entries = parse_salesforce_json(filepath)
            all_entries.extend(entries)
            print(f"Parsed {len(entries)} entries from {filename} (JSON)")

    return all_entries


if __name__ == "__main__":
    import sys
    export_dir = sys.argv[1] if len(sys.argv) > 1 else "salesforce-exports"
    entries = scrape_salesforce(export_dir)

    # Output normalized entries
    output_dir = "unified-logs"
    os.makedirs(output_dir, exist_ok=True)

    for i, entry in enumerate(entries):
        filename = f"{entry['id']}_{i}.json"
        filepath = os.path.join(output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(entry, f, indent=2, default=str)
        print(f"Wrote {filepath}")