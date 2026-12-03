const express = require('express');
const cors = require('cors');
const path = require('path');
const fs = require('fs');

const app = express();
const PORT = process.env.PORT || 5173;

app.use(cors());
app.use(express.json());

// Paths
const UNIFIED_LOGS_DIR = path.join(__dirname, '..', 'unified-logs');
const BUGS_DIR = path.join(__dirname, '..', 'bugs');
const INDEX_PATH = path.join(__dirname, '..', 'index.json');

// Ensure directories exist
fs.mkdirSync(UNIFIED_LOGS_DIR, { recursive: true });
fs.mkdirSync(BUGS_DIR, { recursive: true });

// Helper: load and normalize all log entries
function loadLogs() {
  const entries = [];
  if (!fs.existsSync(UNIFIED_LOGS_DIR)) return entries;

  const files = fs.readdirSync(UNIFIED_LOGS_DIR);
  for (const file of files) {
    if (file.endsWith('.json')) {
      try {
        const data = JSON.parse(fs.readFileSync(path.join(UNIFIED_LOGS_DIR, file), 'utf8'));
        if (Array.isArray(data)) {
          entries.push(...data);
        } else {
          entries.push(data);
        }
      } catch (e) {
        // skip invalid JSON
      }
    }
  }

  // Sort by timestamp descending
  entries.sort((a, b) => (b.timestamp || '').localeCompare(a.timestamp || ''));
  return entries;
}

// Helper: load all bugs
function loadBugs() {
  const bugs = [];
  if (!fs.existsSync(BUGS_DIR)) return bugs;

  const files = fs.readdirSync(BUGS_DIR);
  for (const file of files) {
    if (file.startsWith('bug_') && file.endsWith('.json')) {
      try {
        bugs.push(JSON.parse(fs.readFileSync(path.join(BUGS_DIR, file), 'utf8')));
      } catch (e) {}
    }
  }
  return bugs;
}

// Helper: save a bug
function saveBug(bug) {
  fs.writeFileSync(
    path.join(BUGS_DIR, `bug_${bug.id}.json`),
    JSON.stringify(bug, null, 2)
  );
}

// Helper: normalize entry fields
function normalizeEntry(entry) {
  return {
    id: entry.id || '',
    source: entry.source || 'unknown',
    timestamp: entry.timestamp || new Date().toISOString(),
    level: ['error', 'warn', 'info', 'debug'].includes(entry.level) ? entry.level : 'info',
    component: entry.component || 'unknown',
    message: entry.message || '',
    stack_trace: entry.stack_trace || entry.stackTrace || '',
    url: entry.url || '',
    metadata: entry.metadata || {},
  };
}

// Routes

// Serve the dashboard HTML
app.get('/', (req, res) => {
  const htmlPath = path.join(__dirname, 'dashboard.html');
  if (fs.existsSync(htmlPath)) {
    res.sendFile(htmlPath);
  } else {
    res.send('<h1>Dashboard HTML not found</h1>');
  }
});

// API: Get all logs with filtering and pagination
app.get('/api/logs', (req, res) => {
  let logs = loadLogs();

  // Filter by source
  if (req.query.source) {
    logs = logs.filter(l => l.source === req.query.source);
  }

  // Filter by level
  if (req.query.level) {
    logs = logs.filter(l => l.level === req.query.level);
  }

  // Filter by component
  if (req.query.component) {
    logs = logs.filter(l => l.component === req.query.component);
  }

  // Search in message
  if (req.query.search) {
    const term = req.query.search.toLowerCase();
    logs = logs.filter(l => (l.message || '').toLowerCase().includes(term));
  }

  // Pagination
  const page = parseInt(req.query.page) || 1;
  const perPage = parseInt(req.query.per_page) || 50;
  const total = logs.length;
  const start = (page - 1) * perPage;
  const end = start + perPage;
  const paginated = logs.slice(start, end);

  res.json({
    entries: paginated,
    total,
    page,
    per_page: perPage,
    pages: Math.ceil(total / perPage),
  });
});

// API: Get all bugs
app.get('/api/bugs', (req, res) => {
  const bugs = loadBugs();
  res.json({ bugs });
});

// API: Create a bug from a log entry
app.post('/api/bugs', (req, res) => {
  const { log_id, message } = req.body;

  if (!log_id) {
    return res.status(400).json({ error: 'log_id required' });
  }

  const logs = loadLogs();
  const selectedLog = logs.find(l => l.id === log_id);

  if (!selectedLog) {
    return res.status(404).json({ error: `log ${log_id} not found` });
  }

  const bug = {
    id: selectedLog.id,
    source: selectedLog.source,
    component: selectedLog.component,
    message: message || selectedLog.message,
    timestamp: selectedLog.timestamp,
    severity: selectedLog.level,
    status: 'new',
    related_logs: [selectedLog.id],
    actions: [],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };

  saveBug(bug);

  res.json({
    success: true,
    bug_file: `bug_${bug.id}.json`,
    message: `Bug created from log ${log_id}`,
  });
});

// API: Get or update a specific bug
app.get('/api/bugs/:id', (req, res) => {
  const bugs = loadBugs();
  const bug = bugs.find(b => b.id === req.params.id);
  if (bug) {
    res.json(bug);
  } else {
    res.status(404).json({ error: 'Bug not found' });
  }
});

app.put('/api/bugs/:id', (req, res) => {
  const bugs = loadBugs();
  const idx = bugs.findIndex(b => b.id === req.params.id);
  if (idx === -1) {
    return res.status(404).json({ error: 'Bug not found' });
  }

  const { status, message, note } = req.body;

  if (status) bugs[idx].status = status;
  if (message) bugs[idx].message = message;
  bugs[idx].updatedAt = new Date().toISOString();

  if (note) {
    bugs[idx].actions = bugs[idx].actions || [];
    bugs[idx].actions.push({
      type: 'user_note',
      message: note,
      timestamp: new Date().toISOString(),
      by: 'dashboard-user',
    });
  }

  saveBug(bugs[idx]);
  res.json(bugs[idx]);
});

// API: Resolve a bug
app.post('/api/bugs/:id/resolve', (req, res) => {
  const bugs = loadBugs();
  const bug = bugs.find(b => b.id === req.params.id);
  if (!bug) {
    return res.status(404).json({ error: 'Bug not found' });
  }

  bug.status = 'resolved';
  bug.resolvedAt = new Date().toISOString();
  bug.updatedAt = new Date().toISOString();

  saveBug(bug);
  res.json({ success: true, bug });
});

// API: Dashboard statistics
app.get('/api/stats', (req, res) => {
  const logs = loadLogs();
  const bugs = loadBugs();

  const levelCounts = { error: 0, warn: 0, info: 0, debug: 0 };
  for (const log of logs) {
    const lvl = log.level || 'info';
    levelCounts[lvl] = (levelCounts[lvl] || 0) + 1;
  }

  const statusCounts = {};
  for (const bug of bugs) {
    const st = bug.status || 'new';
    statusCounts[st] = (statusCounts[st] || 0) + 1;
  }

  const recentLogs = [...logs].sort(
    (a, b) => (b.timestamp || '').localeCompare(a.timestamp || '')
  ).slice(0, 5);

  res.json({
    levelCounts,
    statusCounts,
    totalLogs: logs.length,
    totalBugs: bugs.length,
    recentLogs,
  });
});

// Start server
app.listen(PORT, () => {
  console.log(`Unified Log Aggregation Dashboard running at http://localhost:${PORT}`);
  console.log(`Logs directory: ${UNIFIED_LOGS_DIR}`);
  console.log(`Bugs directory: ${BUGS_DIR}`);
});
