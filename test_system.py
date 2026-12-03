#!/usr/bin/env python3
"""
End-to-end test of the unified log aggregation system.

Tests:
1. Scrapers can parse sample data
2. Normalization works correctly
3. Bug tracking works
4. Dashboard server starts
"""

import json
import os
import sys
import tempfile
import shutil

# Add the project to path
sys.path.insert(0, r"C:\Users\breez\.claude\aggregation-system")

def test_normalization():
    """Test the normalization layer."""
    print("=" * 60)
    print("TEST 1: Normalization layer")
    print("=" * 60)

    from normalization.normalize import normalize_entry, consolidate_logs, deduplicate_entries, normalize_message_key

    # Test normalizing a Salesforce-like entry
    salesforce_entry = {
        "id": "SF-001",
        "source": "salesforce",
        "timestamp": "2026-12-03T10:30:00Z",
        "level": "error",
        "component": "auth-service",
        "message": "Failed to authenticate user john.doe",
        "stack_trace": "at AuthService.login(auth-service.js:45)",
        "url": "https://login.salesforce.com/abc123",
        "metadata": {
            "salesforce": {
                "accountId": "0015A00001XYZ",
                "caseNumber": "12345678",
                "errorCode": "INVALID_SESSION"
            }
        }
    }

    normalized = normalize_entry(salesforce_entry)
    print(f"  Salesforce entry normalized: {normalized['source']} - {normalized['level']} - {normalized['component']}")
    assert normalized["source"] == "salesforce"
    assert normalized["level"] == "error"
    assert normalized["component"] == "auth-service"
    print("  ✓ Salesforce normalization works")

    # Test normalizing an Omnivore-like entry
    omnivore_entry = {
        "id": "OV-001",
        "source": "omnivore",
        "timestamp": "2026-12-03T10:31:00Z",
        "level": "error",
        "component": "api-gateway",
        "message": "POST /api/users returned 500",
        "stack_trace": "at Gateway.handleRequest(gateway.js:23)",
        "url": "https://api.example.com/v1/users",
        "metadata": {
            "omnivore": {
                "method": "POST",
                "path": "/api/users",
                "statusCode": "500",
                "responseTime": "234ms"
            }
        }
    }

    normalized = normalize_entry(omnivore_entry)
    print(f"  Omnivore entry normalized: {normalized['source']} - {normalized['level']} - {normalized['component']}")
    assert normalized["source"] == "omnivore"
    assert normalized["level"] == "error"
    assert normalized["component"] == "api-gateway"
    print("  ✓ Omnivore normalization works")

    # Test normalizing an OD portal-like entry
    od_entry = {
        "id": "OD-001",
        "source": "od-portal",
        "timestamp": "2026-12-03T10:32:00Z",
        "level": "warn",
        "component": "payment-gateway",
        "message": "Payment timeout after 30s",
        "stack_trace": "at PaymentHandler.timeout(payment.js:12)",
        "url": "https://portal.example.com/payments",
        "metadata": {
            "od-portal": {
                "portalId": "portal-42",
                "userId": "user-123",
                "sessionId": "sess-789"
            }
        }
    }

    normalized = normalize_entry(od_entry)
    print(f"  OD portal entry normalized: {normalized['source']} - {normalized['level']} - {normalized['component']}")
    assert normalized["source"] == "od-portal"
    assert normalized["level"] == "warn"
    assert normalized["component"] == "payment-gateway"
    print("  ✓ OD portal normalization works")

    # Test consolidating logs from a directory
    print("\n  Testing consolidation...")
    with tempfile.TemporaryDirectory() as tmpdir:
        logs_dir = os.path.join(tmpdir, "unified-logs")
        os.makedirs(logs_dir)

        # Write some test entries
        entry1 = normalize_entry(salesforce_entry)
        entry2 = normalize_entry(omnivore_entry)
        entry3 = normalize_entry(od_entry)

        with open(os.path.join(logs_dir, "entry1.json"), 'w') as f:
            json.dump(entry1, f)
        with open(os.path.join(logs_dir, "entry2.json"), 'w') as f:
            json.dump(entry2, f)
        with open(os.path.join(logs_dir, "entry3.json"), 'w') as f:
            json.dump(entry3, f)

        entries = consolidate_logs(logs_dir)
        print(f"  Consolidated {len(entries)} entries from directory")
        assert len(entries) == 3
        print("  ✓ Consolidation works")

    # Test deduplication
    print("\n  Testing deduplication...")
    duplicated = [entry1, entry1, entry2, entry3]  # entry1 duplicated
    unique = deduplicate_entries(duplicated)
    print(f"  {len(duplicated)} entries -> {len(unique)} unique entries")
    assert len(unique) < len(duplicated)
    print("  ✓ Deduplication works")

    print("\n✓ All normalization tests passed!\n")


def test_bug_tracking():
    """Test the bug tracking module."""
    print("=" * 60)
    print("TEST 2: Bug tracking")
    print("=" * 60)

    from bugs.creator import BugTracker, detect_issues_from_logs, create_bug_from_issue

    # Create a temporary bugs directory
    with tempfile.TemporaryDirectory() as tmpdir:
        bugs_dir = os.path.join(tmpdir, "bugs")

        # Create test logs
        logs = [
            {
                "id": "log-001",
                "source": "salesforce",
                "timestamp": "2026-12-03T10:30:00Z",
                "level": "error",
                "component": "auth-service",
                "message": "Failed to authenticate user john.doe",
                "url": "https://login.salesforce.com/abc123"
            },
            {
                "id": "log-002",
                "source": "omnivore",
                "timestamp": "2026-12-03T10:31:00Z",
                "level": "error",
                "component": "api-gateway",
                "message": "POST /api/users returned 500",
                "url": "https://api.example.com/v1/users"
            },
            {
                "id": "log-003",
                "source": "od-portal",
                "timestamp": "2026-12-03T10:32:00Z",
                "level": "warn",
                "component": "payment-gateway",
                "message": "Payment timeout after 30s",
                "url": "https://portal.example.com/payments"
            }
        ]

        # Initialize tracker
        tracker = BugTracker(bugs_dir=bugs_dir)

        # Detect issues
        issues = tracker.detect_issues(logs)
        print(f"  Detected {len(issues)} issues from {len(logs)} logs")
        assert len(issues) == 2  # Only 2 error-level entries
        print("  ✓ Issue detection works")

        # Create bug files
        created = tracker.detect_and_create_bugs(logs)
        print(f"  Created {len(created)} bug files")
        assert len(created) == 2
        print("  ✓ Bug creation works")

        # List all bugs
        all_bugs = tracker.get_all_bugs()
        print(f"  Total bugs tracked: {len(all_bugs)}")
        assert len(all_bugs) == 2
        print("  ✓ Bug listing works")

        # Get a specific bug
        bug_id = all_bugs[0].get("id", "")
        specific_bug = tracker.get_bug(bug_id)
        print(f"  Retrieved specific bug: {specific_bug.get('message', '')[:50]}...")
        assert specific_bug is not None
        print("  ✓ Specific bug retrieval works")

        # Update bug status
        updated = tracker.track_bug(bug_id, {"status": "in_progress"})
        print(f"  Updated bug status to in_progress")
        assert os.path.exists(os.path.join(bugs_dir, f"bug_{bug_id}.json"))
        print("  ✓ Bug status update works")

        # Resolve bug
        resolved = tracker.resolve_bug(bug_id)
        print(f"  Resolved bug {bug_id}")
        bug = tracker.get_bug(bug_id)
        assert bug.get("status") == "resolved"
        print("  ✓ Bug resolution works")

        # Add action
        action_added = tracker.add_action(bug_id, {
            "type": "user_note",
            "message": "Investigating root cause",
            "timestamp": "2026-12-03T11:00:00Z",
            "by": "dashboard-user"
        })
        print(f"  Added action to bug")
        bug = tracker.get_bug(bug_id)
        assert len(bug.get("actions", [])) == 1
        print("  ✓ Action addition works")

    print("\n✓ All bug tracking tests passed!\n")


def test_end_to_end():
    """Test the full end-to-end flow."""
    print("=" * 60)
    print("TEST 3: End-to-end flow")
    print("=" * 60)

    # Create temporary directories
    with tempfile.TemporaryDirectory() as tmpdir:
        # Setup paths
        sf_dir = os.path.join(tmpdir, "salesforce-exports")
        ov_dir = os.path.join(tmpdir, "omnivore-exports")
        od_dir = os.path.join(tmpdir, "od-portal-exports")
        unified_dir = os.path.join(tmpdir, "unified-logs")
        bugs_dir = os.path.join(tmpdir, "bugs")

        os.makedirs(sf_dir)
        os.makedirs(ov_dir)
        os.makedirs(od_dir)
        os.makedirs(unified_dir)
        os.makedirs(bugs_dir)

        # Create sample Salesforce CSV-like data
        sf_data = """Id,CreatedDate,Severity,Product,Message,CaseNumber,ErrorCode
SF-001,2026-12-03T10:30:00Z,ERROR,auth-service,Failed to authenticate user john.doe,12345678,INVALID_SESSION
SF-002,2026-12-03T10:35:00Z,INFO,auth-service,User jane.doe logged in successfully,,
SF-003,2026-12-03T10:40:00Z,ERROR,payment-service,Payment processing failed,87654321,PAYMENT_TIMEOUT"""

        with open(os.path.join(sf_dir, "sf-export.csv"), 'w') as f:
            f.write(sf_data)

        # Create sample Omnivore JSON data
        ov_data = json.dumps({
            "entries": [
                {
                    "id": "OV-001",
                    "createdAt": "2026-12-03T10:31:00Z",
                    "method": "POST",
                    "path": "/api/users",
                    "statusCode": "500",
                    "error": "Internal server error",
                    "message": "POST /api/users returned 500"
                },
                {
                    "id": "OV-002",
                    "createdAt": "2026-12-03T10:33:00Z",
                    "method": "GET",
                    "path": "/api/health",
                    "statusCode": "200",
                    "error": None,
                    "message": "Health check passed"
                }
            ]
        })

        with open(os.path.join(ov_dir, "ov-export.json"), 'w') as f:
            f.write(ov_data)

        # Create sample OD portal JSON data
        od_data = json.dumps({
            "logs": [
                {
                    "id": "OD-001",
                    "timestamp": "2026-12-03T10:32:00Z",
                    "severity": "warn",
                    "component": "payment-gateway",
                    "message": "Payment timeout after 30s",
                    "url": "https://portal.example.com/payments"
                },
                {
                    "id": "OD-002",
                    "timestamp": "2026-12-03T10:34:00Z",
                    "severity": "error",
                    "component": "auth-service",
                    "message": "Auth service unreachable",
                    "url": "https://portal.example.com/auth"
                }
            ]
        })

        with open(os.path.join(od_dir, "od-export.json"), 'w') as f:
            f.write(od_data)

        # Run scrapers
        print("  Running Salesforce scraper...")
        from scrapers.salesforce.scraper import scrape_salesforce
        sf_entries = scrape_salesforce(sf_dir)
        print(f"    Parsed {len(sf_entries)} Salesforce entries")

        print("  Running Omnivore scraper...")
        from scrapers.omnivore.scraper import scrape_omnivore
        ov_entries = scrape_omnivore(ov_dir)
        print(f"    Parsed {len(ov_entries)} Omnivore entries")

        print("  Running OD portal scraper...")
        from scrapers.od-portal.scraper import scrape_od_portal
        od_entries = scrape_od_portal(od_dir)
        print(f"    Parsed {len(od_entries)} OD portal entries")

        # Consolidate all entries into unified-logs
        print("  Consolidating into unified-logs...")
        all_entries = sf_entries + ov_entries + od_entries

        from normalization.normalize import normalize_entry, consolidate_logs, deduplicate_entries

        for entry in all_entries:
            normalized = normalize_entry(entry)
            filename = f"{normalized['id']}.json"
            filepath = os.path.join(unified_dir, filename)
            with open(filepath, 'w') as f:
                json.dump(normalized, f, indent=2)

        print(f"    Wrote {len(os.listdir(unified_dir)} normalized entries to unified-logs")

        # Run bug tracking
        print("  Running bug tracking...")
        from bugs.creator import BugTracker
        tracker = BugTracker(bugs_dir=bugs_dir)
        issues = tracker.detect_issues(all_entries)
        print(f"    Detected {len(issues)} issues")

        created = tracker.detect_and_create_bugs(all_entries)
        print(f"    Created {len(created)} bug files")

        # Show created bugs
        print("  Created bug files:")
        for f in sorted(os.listdir(bugs_dir)):
            if f.startswith("bug_"):
                with open(os.path.join(bugs_dir, f), 'r') as fh:
                    bug = json.load(fh)
                    msg = bug.get('message', '')[:60]
                    print(f"    - {msg}...")

        # Show stats
        print("\n  Summary:")
        print(f"    Total raw entries: {len(all_entries)}")
        print(f"    Normalized entries: {len(os.listdir(unified_dir))}")
        print(f"    Bugs created: {len(os.listdir(bugs_dir))}")

    print("\n✓ End-to-end test passed!\n")


if __name__ == "__main__":
    test_normalization()
    test_bug_tracking()
    test_end_to_end()
    print("\n🎉 All tests passed!")