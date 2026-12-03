#!/usr/bin/env python3
"""
Web dashboard for the unified log aggregation system.

Provides a web interface to:
- Search and filter normalized logs
- View source platform context
- Create and track bugs
- Links back to source systems
"""

from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_cors import CORS
import json
import os
from typing import List, Dict, Any

from normalization.consolidate_logs import consolidate_logs, deduplicate_entries
from bugs.creator import BugTracker, detect_issues_from_logs, create_bug_from_issue

app = Flask(__name__, static_folder="../static", template_folder=".")
CORS(app)

# Paths
UNIFIED_LOGS_DIR = os.path.join(os.path.dirname(__file__), "..", "unified-logs")
BUGS_DIR = os.path.join(os.path.dirname(__file__), "..", "bugs")
INDEX_PATH = os.path.join(os.path.dirname(__file__), "..", "index.json")


def get_logs() -> List[Dict[str, Any]]:
    """Load and consolidate all normalized log entries."""
    entries = consolidate_logs(UNIFIED_LOGS_DIR)
    entries = deduplicate_entries(entries)

    # Load index if exists for additional metadata
    if os.path.exists(INDEX_PATH):
        try:
            with open(INDEX_PATH, 'r', encoding='utf-8') as f:
                index = json.load(f)
                # Merge any index data
        except (json.JSONDecodeError, Exception):
            pass

    # Sort by timestamp (newest first)
    entries.sort(key=lambda e: e.get("timestamp", ""), reverse=True)
    return entries


def get_bugs() -> List[Dict[str, Any]]:
    """Load all tracked bugs."""
    tracker = BugTracker(bugs_dir=BUGS_DIR)
    return tracker.get_all_bugs()


@app.route("/")
def index():
    """Main dashboard page."""
    logs = get_logs()
    bugs = get_bugs()
    return render_template("dashboard.html", logs=logs, bugs=bugs)


@app.route("/api/logs")
def api_logs():
    """API endpoint to get logs with filtering."""
    logs = get_logs()

    # Filter by source
    source = request.args.get("source")
    if source:
        logs = [l for l in logs if l.get("source") == source]

    # Filter by level
    level = request.args.get("level")
    if level:
        logs = [l for l in logs if l.get("level") == level]

    # Filter by component
    component = request.args.get("component")
    if component:
        logs = [l for l in logs if l.get("component") == component]

    # Search term in message
    search = request.args.get("search")
    if search:
        logs = [l for l in logs if search.lower() in l.get("message", "").lower()]

    # Pagination
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 50))
    total = len(logs)
    start = (page - 1) * per_page
    end = start + per_page
    paginated = logs[start:end]

    return jsonify({
        "entries": paginated,
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page if per_page > 0 else 0,
    })


@app.route("/api/bugs")
def api_bugs():
    """API endpoint to get all bugs."""
    bugs = get_bugs()
    return jsonify({"bugs": bugs})


@app.route("/api/bugs", methods=["POST"])
def api_create_bug():
    """API endpoint to create a new bug from a log entry."""
    data = request.get_json()

    log_id = data.get("log_id")
    message = data.get("message", "")

    if not log_id:
        return jsonify({"error": "log_id required"}), 400

    # Load the corresponding log entry
    logs = get_logs()
    selected_log = None
    for log in logs:
        if log.get("id") == log_id:
            selected_log = log
            break

    if not selected_log:
        return jsonify({"error": f"log {log_id} not found"}), 404

    # Create bug from the log entry
    tracker = BugTracker(bugs_dir=BUGS_DIR)
    bug_file = tracker.create_bug_file({
        "id": selected_log.get("id", ""),
        "source": selected_log.get("source", ""),
        "component": selected_log.get("component", ""),
        "message": message or selected_log.get("message", ""),
        "timestamp": selected_log.get("timestamp", ""),
        "severity": selected_log.get("level", "info"),
        "status": "new",
        "related_logs": [selected_log.get("id", "")],
        "actions": [],
    })

    return jsonify({
        "success": True,
        "bug_file": bug_file,
        "message": f"Bug created from log {log_id}",
    })


@app.route("/api/bugs/<bug_id>", methods=["GET", "PUT"])
def api_bug_detail(bug_id):
    """API endpoint to get or update a specific bug."""
    tracker = BugTracker(bugs_dir=BUGS_DIR)

    if request.method == "GET":
        bug = tracker.get_bug(bug_id)
        if bug:
            return jsonify(bug)
        return jsonify({"error": "Bug not found"}), 404

    elif request.method == "PUT":
        data = request.get_json()
        updates = {}

        if "status" in data:
            updates["status"] = data["status"]
        if "message" in data:
            updates["message"] = data["message"]
        if "note" in data:
            # Add a note/action
            tracker.add_action(bug_id, {
                "type": "user_note",
                "message": data["note"],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "by": "dashboard-user",
            })

        filepath = tracker.track_bug(bug_id, updates)

        # Return updated bug
        bug = tracker.get_bug(bug_id)
        if bug:
            return jsonify(bug)
        return jsonify({"error": "Bug not found after update"}), 404


@app.route("/api/bugs/<bug_id>/resolve", methods=["POST"])
def api_resolve_bug(bug_id):
    """API endpoint to resolve a bug."""
    tracker = BugTracker(bugs_dir=BUGS_DIR)
    tracker.resolve_bug(bug_id)

    bug = tracker.get_bug(bug_id)
    if bug:
        return jsonify({"success": True, "bug": bug})
    return jsonify({"error": "Bug not found"}), 404


@app.route("/api/stats")
def api_stats():
    """API endpoint for dashboard statistics."""
    logs = get_logs()
    bugs = get_bugs()

    # Count by level
    level_counts = {"error": 0, "warn": 0, "info": 0, "debug": 0}
    for log in logs:
        level = log.get("level", "info")
        level_counts[level] = level_counts.get(level, 0) + 1

    # Count by status
    status_counts = {}
    for bug in bugs:
        status = bug.get("status", "new")
        status_counts[status] = status_counts.get(status, 0) + 1

    # Recent activity
    recent_logs = sorted(logs, key=lambda l: l.get("timestamp", ""), reverse=True)[:5]

    return jsonify({
        "levelCounts": level_counts,
        "statusCounts": status_counts,
        "totalLogs": len(logs),
        "totalBugs": len(bugs),
        "recentLogs": recent_logs,
    })


@app.route("/static/<path:path>")
def send_static(path):
    """Serve static files."""
    return send_from_directory("dashboard/static", path)


if __name__ == "__main__":
    import sys

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000

    # Create basic dashboard HTML if it doesn't exist
    html_path = os.path.join(os.path.dirname(__file__), "dashboard.html")
    if not os.path.exists(html_path):
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write("""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Unified Log Aggregation Dashboard</title>
    <style>
        body { font-family: system-ui, -apple-system, sans-serif; margin: 0; padding: 20px; background: #0a0a0a; color: #e0e0e0; }
        .container { max-width: 1200px; margin: 0 auto; }
        h1 { color: #fff; margin-bottom: 20px; }
        .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 20px; }
        .card { background: #1a1a1a; border-radius: 8px; padding: 16px; }
        .card h3 { margin-top: 0; color: #888; font-size: 14px; }
        .card.error .badge { background: #e53e3e; }
        .card.warn .badge { background: #d2992e; }
        .card.info .badge { background: #3182ce; }
        .card.debug .badge { background: #68d391; }
        .badge { display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 12px; font-weight: bold; margin-right: 4px; }
        .logs { height: 400px; overflow-y: auto; border: 1px solid #333; border-radius: 4px; padding: 8px; }
        .log-entry { padding: 8px; margin: 4px 0; border-radius: 4px; cursor: pointer; transition: background 0.2s; }
        .log-entry.error { background: #fee2e2; color: #991b1b; }
        .log-entry.warn { background: #fff7e5; color: #92400e; }
        .log-entry.info { background: #eff6ff; color: #1d4ed8; }
        .log-entry.debug { background: #f0fdf4; color: #052e16; }
        .log-entry:hover { background: #3f3f4f; }
        .bug-list { margin-top: 20px; }
        .bug-entry { padding: 8px; margin: 4px 0; border-radius: 4px; background: #2a2a2a; }
        .bug-entry.resolved { background: #374151; text-decoration: line-through; color: #6b7280; }
        input, select, textarea { width: 100%; padding: 8px; margin: 8px 0; box-sizing: border-box; background: #1a1a1a; border: 1px solid #333; border-radius: 4px; color: #e0e0e0; }
        button { padding: 8px 16px; background: #3182ce; color: white; border: none; border-radius: 4px; cursor: pointer; font-size: 14px; }
        button:hover { background: #2c5aa0; }
        button.danger { background: #e53e3e; }
        button.danger:hover { background: #c53030; }
        .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin: 20px 0; }
        .stat-card { background: #1a1a1a; padding: 12px; border-radius: 6px; text-align: center; }
    </style>
</head>
<body>
    <div class="container">
        <h1>Unified Log Aggregation Dashboard</h1>

        <div class="stats" id="stats">
            <div class="stat-card" id="totalLogs">Loading...</div>
            <div class="stat-card" id="totalBugs">Loading...</div>
            <div class="stat-card" id="errorCount">Loading...</div>
            <div class="stat-card" id="warnCount">Loading...</div>
        </div>

        <div class="grid">
            <div class="card error">
                <h3>Errors <span class="badge" id="errorBadge">0</span></h3>
                <div class="logs" id="errorLogs"></div>
            </div>
            <div class="card warn">
                <h3>Warnings <span class="badge" id="warnBadge">0</span></h3>
                <div class="logs" id="warnLogs"></div>
            </div>
        </div>

        <div class="grid">
            <div class="card info">
                <h3>Info <span class="badge" id="infoBadge">0</span></h3>
                <div class="logs" id="infoLogs"></div>
            </div>
            <div class="card debug">
                <h3>Debug <span class="badge" id="debugBadge">0</span></h3>
                <div class="logs" id="debugLogs"></div>
            </div>
        </div>

        <h2>Bug Tracker</h2>
        <div class="bug-list" id="bugList">
            <p>Loading bugs...</p>
        </div>

        <div style="margin: 20px 0;">
            <input type="text" id="newBugMessage" placeholder="Bug message (optional, defaults from log)">
            <button onclick="createBugFromSelected()">Create Bug from Selected Log</button>
        </div>

        <script>
            let allLogs = [];
            let selectedLogId = null;

            // Fetch logs and stats
            async function loadDashboard() {
                const resp = await fetch('/api/stats');
                const stats = await resp.json();

                document.getElementById('totalLogs').textContent = stats.totalLogs;
                document.getElementById('totalBugs').textContent = stats.totalBugs;
                document.getElementById('errorBadge').textContent = stats.levelCounts.error || 0;
                document.getElementById('warnBadge').textContent = stats.levelCounts.warn || 0;
                document.getElementById('infoBadge').textContent = stats.levelCounts.info || 0;
                document.getElementById('debugBadge').textContent = stats.levelCounts.debug || 0;

                // Fetch logs by level
                fetch('/api/logs?level=error').then(r => r.json()).then(data => {
                    renderLogs(data.entries, 'errorLogs', 'error');
                });
                fetch('/api/logs?level=warn').then(r => r.json()).then(data => {
                    renderLogs(data.entries, 'warnLogs', 'warn');
                });
                fetch('/api/logs?level=info').then(r => r.json()).then(data => {
                    renderLogs(data.entries, 'infoLogs', 'info');
                });
                fetch('/api/logs?level=debug').then(r => r.json()).then(data => {
                    renderLogs(data.entries, 'debugLogs', 'debug');
                });

                // Fetch bugs
                fetch('/api/bugs').then(r => r.json()).then(data => {
                    renderBugs(data.bugs);
                });
            }

            function renderLogs(entries, containerId, levelClass) {
                const container = document.getElementById(containerId);
                container.innerHTML = '';
                allLogs = allLogs.filter(l => !l.id || entries.some(e => e.id === l.id));

                entries.forEach(entry => {
                    const div = document.createElement('div');
                    div.className = `log-entry ${levelClass}`;
                    div.title = entry.message || entry.id;
                    div.textContent = truncate(entry.message || entry.id || 'unknown', 120);
                    div.onclick = () => selectLog(entry.id);
                    container.appendChild(div);
                });
            }

            function truncate(str, max) {
                return str.length > max ? str.substring(0, max) + '...' : str;
            }

            function renderBugs(bugs) {
                const list = document.getElementById('bugList');
                list.innerHTML = '';

                if (bugs.length === 0) {
                    list.innerHTML = '<p>No bugs tracked yet</p>';
                    return;
                }

                bugs.forEach(bug => {
                    const resolved = bug.status === 'resolved';
                    const div = document.createElement('div');
                    div.className = `bug-entry${resolved ? ' resolved' : ''}`;
                    div.innerHTML = `
                        <div style="font-weight: bold; cursor: pointer;" onclick="selectBug('${bug.id}')">
                            ${bug.message || bug.id.substring(0, 8)}...
                        </div>
                        <div style="font-size: 12px; color: #666; margin: 4px 0;">
                            Source: ${bug.source || 'unknown'} | Status: ${bug.status || 'new'}
                        </div>
                        ${bug.actions && bug.actions.length > 0 ? `
                            <div style="font-size: 11px; color: #888;">
                                ${bug.actions.map(a => `${a.by || 'sys'}: ${a.message || ''}`).join('<br>')}
                            </div>
                        ` : ''}
                    `;
                    list.appendChild(div);
                });
            }

            function selectLog(id) {
                selectedLogId = id;
                // Highlight the selected log
                document.querySelectorAll('.log-entry').forEach(el => {
                    el.style.background = el.getAttribute('data-id') === id ? '#4a4a4a' : '';
                });
            }

            function selectBug(id) {
                // Navigate to bug detail
                alert(`Bug ${id}: viewing details`);
            }

            async function createBugFromSelected() {
                if (!selectedLogId) {
                    alert('Select a log entry first');
                    return;
                }

                const resp = await fetch('/api/bugs', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        log_id: selectedLogId,
                        message: document.getElementById('newBugMessage').value || ''
                    })
                });
                const data = await resp.json();
                if (data.success) {
                    alert('Bug created: ' + data.message);
                    loadDashboard();
                } else {
                    alert('Failed to create bug: ' + (data.error || 'unknown error'));
                }
            }

            // Initial load
            loadDashboard();
        </script>
</body>
</html>""")

    print(f"Created dashboard HTML at {html_path}")

    app.run(host="0.0.0.0", port=port, debug=False)