# Claude MCP Data Engineer Server

[![CI](https://github.com/itsnikhile/claude-mcp-data-engineer/actions/workflows/ci.yml/badge.svg)](https://github.com/itsnikhile/claude-mcp-data-engineer/actions/workflows/ci.yml)
[![Python 3.11 | 3.12](https://img.shields.io/badge/Python-3.11%20%7C%203.12-blue.svg)](.github/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-server-8A63D2)](#mcp-tools)

> A Claude MCP server with 7 data engineering tools: SQL formatting, DDL generation, CSV analysis, dbt model generation, Snowflake DDL, pipeline config validation, and ETL lineage summaries.

Built by [Nikhil E](https://github.com/itsnikhile), AI and Data Engineer.

<p align="center">
  <img src="docs/assets/how-it-works.gif" width="900"
       alt="Animated flow. You ask Claude to format SQL and check a CSV. Claude picks the format_sql and analyze_csv tools. The local MCP server runs plain Python code with no API key. The formatted result goes back to Claude.">
</p>

## What This Project Does

Data engineers repeat the same small tasks all day. Format this query. Turn this JSON sample into a table definition. Tell me what is in this CSV. This server gives Claude 7 tools for exactly that kind of work, so you can ask in plain English and get a usable result back.

The server runs locally over stdio, which is how Claude Desktop and other MCP clients talk to local tools. The tools themselves are plain Python functions. They need no API key and no network access.

## Highlights

- **7 focused tools:** each one takes text in and returns text out, so Claude can chain them in one conversation
- **Bad input gets a clear error:** empty lists, malformed JSON, and invalid names return a plain error message instead of a crash
- **String values are left alone:** the SQL formatter protects string literals, so a keyword inside a value is never rewritten
- **Honest type guessing:** the CSV analyzer reports BIGINT, DOUBLE, DATE, TIMESTAMP, BOOLEAN, or VARCHAR based on the actual values, with null counts per column
- **Tests need nothing:** 26 tests, no network and no API key required

<p align="center">
  <img src="docs/assets/tools.gif" width="900"
       alt="Animated overview of the 7 tools in three groups. Write SQL and DDL: format_sql, json_to_ddl, generate_snowflake_table. Check your data: analyze_csv, validate_pipeline_config. Build and explain: generate_dbt_model, summarize_etl_lineage.">
</p>

## MCP Tools

| Tool | What it does |
|---|---|
| `format_sql` | Formats a SQL query with keyword capitalization and line breaks |
| `json_to_ddl` | Generates a CREATE TABLE statement from a JSON object or list of objects |
| `analyze_csv` | Reports row count, column types, and null counts for CSV text |
| `generate_dbt_model` | Generates a dbt model with a source reference and a dedup step |
| `validate_pipeline_config` | Checks a pipeline JSON config, including cron schedule values |
| `generate_snowflake_table` | Generates Snowflake CREATE TABLE DDL with optional CLUSTER BY |
| `summarize_etl_lineage` | Turns ETL lineage JSON into a readable step by step flow |

## Demo

You do not need an MCP client to see the tools work:

```bash
python scripts/demo.py
```

Actual output:

```text
format_sql
SELECT id, name
FROM users
LEFT JOIN orders ON users.id = orders.user_id
WHERE status = 'from where select'

json_to_ddl
CREATE TABLE users (
    id    BIGINT PRIMARY KEY,
    name    VARCHAR(255),
    salary    DOUBLE PRECISION,
    joined    DATE
);

analyze_csv
Rows     : 3
Columns  : 4

Column                    Type             Nulls
--------------------------------------------------
id                        BIGINT               0
name                      VARCHAR              1
joined                    DATE                 0
amount                    DOUBLE               1
```

Note the string literal in the SQL. It contains the words from, where, and select, and the formatter leaves it exactly as written.

## Architecture

```mermaid
flowchart LR
    A[You] --> B[Claude Desktop or MCP client]
    B -->|stdio| C[FastMCP server<br/>src/server.py]
    C --> D[7 tool functions]
    D --> E[Text result]
    E --> B
```

Everything lives in one file, `src/server.py`. That is a deliberate choice for a server this size. Each tool is a small function with its own input checks, and the tests import the same functions the server exposes.

## Quick Start

### Prerequisites

- Python 3.11 or 3.12
- An MCP client, for example Claude Desktop

### 1. Clone and install

```bash
git clone https://github.com/itsnikhile/claude-mcp-data-engineer
cd claude-mcp-data-engineer
pip install -r requirements.txt
```

### 2. Try the demo

```bash
python scripts/demo.py
```

### 3. Connect Claude Desktop

Add this to your `claude_desktop_config.json`. Replace the path with the real location of this repo on your machine. On Windows that looks like `C:/Users/you/claude-mcp-data-engineer/src/server.py`.

```json
{
  "mcpServers": {
    "data-engineer": {
      "command": "python",
      "args": ["/path/to/claude-mcp-data-engineer/src/server.py"]
    }
  }
}
```

Restart Claude Desktop, then ask something like: "Format this SQL: select id, name from users where status = 'active'". Claude should call `format_sql` and show you the result.

The same config is checked in as `claude_desktop_config.json` if you want to copy it.

## Project Structure

```text
claude-mcp-data-engineer/
├── src/
│   ├── __init__.py
│   └── server.py                  # FastMCP server and all 7 tools
├── scripts/
│   ├── demo.py                    # Run 3 tools directly, no client needed
│   └── make_readme_gifs.py        # Regenerate the README GIFs
├── docs/assets/                   # Animated README GIFs
├── tests/test_server.py           # 26 tests
├── claude_desktop_config.json     # Example client config
├── pyproject.toml
└── requirements.txt
```

## Tech Stack

| Layer | Choice |
|---|---|
| Language | Python 3.11 and 3.12 in CI, 3.10 or newer supported |
| MCP | FastMCP from the official MCP Python SDK, pinned below version 2 |
| Transport | stdio |
| Tests and CI | pytest, GitHub Actions |

The MCP SDK pin matters. Version 2 of the SDK renamed FastMCP, so an unpinned install breaks the import. The requirement is `mcp[cli]>=1.0,<2` until the server is migrated.

## Testing and CI

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
# or: make test
```

CI runs the tests and the demo on Python 3.11 and 3.12 for every push to `main` and every pull request. The tests cover the normal path for each tool plus the bad input cases that used to crash, like an empty JSON list, a header only CSV, and an out of range cron schedule.

## Roadmap

- Migrate to version 2 of the MCP Python SDK once the new API settles
- A tool that profiles a CSV file by path, not just pasted text
- dbt schema YAML generation to sit next to the model generator

## License

MIT. See [LICENSE](LICENSE).
