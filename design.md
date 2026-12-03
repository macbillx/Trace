# Unified Log Aggregation System Design

## Overview
Aggregate traces and logs from Salesforce, Omnivore, and OD portal into a unified view, automatically create/track bugs, and provide a web dashboard. All integrations based on files, CLI output, or scraping.

## Architecture

### 1. Ingestion Layer (CLI/File Scrapers)
Each platform has a dedicated scraper that outputs normalized JSON.

**salesforce-scraper/**
- Reads Salesforce ticket exports or CLI output
- Extracts: ticket ID, status, subject, error details, timestamps
- Output: `salesforce-exports/*.json`

**omnivore-scraper/**
- Reads Omnivore API log exports
- Extracts: API endpoint, response status, error messages, timestamps
- Output: `omnivore-exports/*.json`

**od-portal-scraper/**
- Scrapes OD portal log files
- Extracts: portal error IDs, user sessions, error messages, timestamps
- Output: `od-portal-exports/*.json`

### 2. Normalization Layer
All scrapers output to a common schema:

```json
{
  "id": "unique-id",           // source-specific ID
  "source": "salesforce|omnivore|od-portal",
  "timestamp": "ISO-8601",
  "level": "error|warn|info|debug",
  "component": "string",
  "message": "string",
  "stack_trace": "optional string",
  "url": "optional string",    // source-specific URL
  "metadata": {                // source-specific extra fields
    "salesforce": {...},
    "omnivore": {...},
    "od-portal": {...}
  }
}
```

### 3. Storage Layer
- `unified-logs/` - Directory of normalized JSON files
- `bugs/` - Directory of bug tracking files
- `index.json` - Search index for the dashboard

### 4. Analysis & Bug Creation
- **Duplicate detection**: Compare new logs against existing ones
- **Error clustering**: Group similar errors together
- **Auto-bug creation**: When new critical errors detected, create Salesforce tickets

### 5. Web Dashboard
- Search and filter normalized logs
- View source platform context
- Bug creation interface
- Links back to source systems

## File Structure
```
aggregation-system/
├── scrapers/
│   ├── salesforce/
│   │   ├── scraper.py       # Salesforce ticket export scraper
│   │   └── config.json      # Salesforce export config
│   ├── omnivore/
│   │   ├── scraper.py       # Omnivore log parser
│   │   └── config.json      # Omnivore export config
│   └── od-portal/
│       ├── scraper.py       # OD portal log scraper
│       └── config.json      # OD portal config
├── normalization/
│   ├── normalize.py         # Normalize to common schema
│   └── schema.json          # Normalized log schema
├── analysis/
│   ├── detector.py          # Error pattern detection
│   └── cluster.py           # Error clustering
├── bugs/
│   ├── creator.py           # Create Salesforce bugs
│   └── tracker.py           # Track bug status
├── dashboard/
│   ├── server.py           # Flask/ FastAPI server
│   └── static/             # React/Vue dashboard
├── unified-logs/           # Normalized log files
├── bugs/                   # Bug tracking files
└── index.json              # Search index