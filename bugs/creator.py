#!/usr/bin/env python3
"""
Bug tracking and creation module.

Auto-creates Salesforce bugs for detected issues and tracks their lifecycle.
Uses file-based approach (no API credentials required - operates on exports).
"""

import json
import os
import re
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any


class BugTracker:
    """Tracks bugs and manages their lifecycle in Salesforce."""

    def __init__(self, bugs_dir: str = "bugs", salesforce_export_dir: str = "salesforce-exports"):
        self.bugs_dir = bugs_dir
        self.salesforce_export_dir = salesforce_export_dir
        os.makedirs(self.bugs_dir, exist_ok=True)

    def detect_issues(self, logs: List[Dict]) -> List[Dict]:
        """
        Detect critical issues from normalized log entries.
        Returns a list of detected issue summaries.
        """
        issues = []

        for log in logs:
            # Filter for error-level entries
            if log.get("level") != "error":
                continue

            message = log.get("message", "")
            component = log.get("component", "")
            source = log.get("source", "")

            # Skip empty messages
            if not message:
                continue

            # Create issue summary
            issue = {
                "id": str(uuid.uuid4()) if 'uuid' in dir() else len(os.listdir(self.bugs_dir)),
                "source": source,
                "component": component,
                "message": message,
                "timestamp": log.get("timestamp", datetime.now(timezone.utc).isoformat()),
                "severity": "high",  # error-level issues are high severity
                "status": "new",
                "related_logs": [log.get("id", "")],
                "actions": [],
            }

            issues.append(issue)

        return issues

    def create_bug_file(self, issue: Dict) -> str:
        """
        Create a bug tracking file in the bugs directory.
        This replaces API-based bug creation with file-based tracking.
        """
        bug_id = issue.get("id", str(uuid.uuid4()))
        filename = f"bug_{bug_id}.json"
        filepath = os.path.join(self.bugs_dir, filename)

        # Add created timestamp
        issue["createdAt"] = datetime.now(timezone.utc).isoformat()
        issue["updatedAt"] = issue["createdAt"]

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(issue, f, indent=2, default=str)

        return filepath

    def track_bug(self, bug_id: str, updates: Dict) -> str:
        """
        Update a bug tracking file.
        """
        filepath = os.path.join(self.bugs_dir, f"bug_{bug_id}.json")

        if not os.path.exists(filepath):
            return ""

        with open(filepath, 'r', encoding='utf-8') as f:
            bug = json.load(f)

        # Apply updates
        for key, value in updates.items():
            bug[key] = value

        bug["updatedAt"] = datetime.now(timezone.utc).isoformat()

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(bug, f, indent=2, default=str)

        return filepath

    def resolve_bug(self, bug_id: str) -> str:
        """
        Mark a bug as resolved.
        """
        return self.track_bug(bug_id, {"status": "resolved", "resolvedAt": datetime.now(timezone.utc).isoformat()})

    def add_action(self, bug_id: str, action: Dict) -> str:
        """
        Add an action/note to a bug.
        """
        filepath = os.path.join(self.bugs_dir, f"bug_{bug_id}.json")

        if not os.path.exists(filepath):
            return ""

        with open(filepath, 'r', encoding='utf-8') as f:
            bug = json.load(f)

        actions = bug.get("actions", [])
        actions.append(action)
        bug["actions"] = actions
        bug["updatedAt"] = datetime.now(timezone.utc).isoformat()

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(bug, f, indent=2, default=str)

        return filepath

    def get_all_bugs(self) -> List[Dict]:
        """Get all tracked bugs."""
        bugs = []

        if not os.path.exists(self.bugs_dir):
            return bugs

        for filename in os.listdir(self.bugs_dir):
            if filename.startswith("bug_") and filename.endswith(".json"):
                filepath = os.path.join(self.bugs_dir, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        bug = json.load(f)
                        bugs.append(bug)
                except (json.JSONDecodeError, Exception):
                    continue

        return bugs

    def get_bug(self, bug_id: str) -> Optional[Dict]:
        """Get a specific bug by ID."""
        filepath = os.path.join(self.bugs_dir, f"bug_{bug_id}.json")

        if not os.path.exists(filepath):
            return None

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, Exception):
            return None

    def detect_and_create_bugs(self, logs: List[Dict]) -> List[str]:
        """
        Detect issues from logs and create bug files.
        Returns list of created bug file paths.
        """
        issues = self.detect_issues(logs)
        created_files = []

        for issue in issues:
            filepath = self.create_bug_file(issue)
            created_files.append(filepath)

            # Also add initial action
            self.add_action(
                issue["id"],
                {
                    "type": "creation",
                    "message": f"Auto-created from {issue['source']} log",
                    "timestamp": issue["timestamp"],
                    "by": "aggregation-system"
                }
            )

        return created_files


# Convenience function
def detect_issues_from_logs(logs: List[Dict]) -> List[Dict]:
    """Detect issues from a list of normalized log entries."""
    tracker = BugTracker()
    return tracker.detect_issues(logs)


def create_bug_from_issue(issue: Dict, bugs_dir: str = "bugs") -> str:
    """Create a bug file from an issue dict."""
    tracker = BugTracker(bugs_dir=bugs_dir)
    return tracker.create_bug_file(issue)


def track_bug_status(bug_id: str, status: str, bugs_dir: str = "bugs") -> str:
    """Track a bug's status update."""
    tracker = BugTracker(bugs_dir=bugs_dir)
    return tracker.track_bug(bug_id, {"status": status})


if __name__ == "__main__":
    import sys
    import uuid

    # Example usage
    logs = []

    # Load logs from unified-logs
    logs_dir = sys.argv[1] if len(sys.argv) > 1 else "unified-logs"

    if os.path.exists(logs_dir):
        for filename in sorted(os.listdir(logs_dir)):
            if filename.endswith('.json'):
                filepath = os.path.join(logs_dir, filename)
                with open(filepath, 'r', encoding='utf-8') as f:
                    try:
                        log = json.load(f)
                        logs.append(log)
                    except json.JSONDecodeError:
                        continue

    print(f"Loaded {len(logs)} log entries")

    # Detect issues
    tracker = BugTracker()
    issues = tracker.detect_issues(logs)
    print(f"Detected {len(issues)} issues")

    # Create bug files
    if issues:
        created = tracker.detect_and_create_bugs(logs)
        print(f"Created {len(created)} bug files")

        # Print bug summaries
        for filepath in created:
            with open(filepath, 'r', encoding='utf-8') as f:
                bug = json.load(f)
                print(f"  Bug: {bug.get('message', '')[:80]}... (ID: {bug.get('id', '')[:8]})")