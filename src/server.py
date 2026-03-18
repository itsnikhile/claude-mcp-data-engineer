"""
Claude MCP Data Engineer Server
A Model Context Protocol server with tools for data engineering tasks.
"""

import json
import re
import csv
import io
from typing import Any
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Data Engineer MCP Server")


# ──────────────────────────────────────────────
# TOOL 1: SQL Formatter
# ──────────────────────────────────────────────
@mcp.tool()
def format_sql(sql: str) -> str:
    """Format and prettify a SQL query with proper indentation and capitalization."""
    keywords = [
        "SELECT", "FROM", "WHERE", "JOIN", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN",
        "FULL OUTER JOIN", "ON", "GROUP BY", "ORDER BY", "HAVING", "LIMIT",
        "INSERT INTO", "VALUES", "UPDATE", "SET", "DELETE FROM", "CREATE TABLE",
        "DROP TABLE", "ALTER TABLE", "WITH", "UNION", "UNION ALL", "EXCEPT",
        "INTERSECT", "AND", "OR", "NOT", "IN", "EXISTS", "BETWEEN", "LIKE",
        "IS NULL", "IS NOT NULL", "AS", "DISTINCT", "CASE", "WHEN", "THEN",
        "ELSE", "END", "COUNT", "SUM", "AVG", "MIN", "MAX", "COALESCE",
        "NULLIF", "CAST", "CONVERT", "PARTITION BY", "OVER", "ROW_NUMBER",
        "RANK", "DENSE_RANK", "LAG", "LEAD",
    ]
    result = sql.strip()
    for kw in keywords:
        result = re.sub(rf'\b{re.escape(kw)}\b', kw, result, flags=re.IGNORECASE)

    newline_keywords = [
        "SELECT", "FROM", "WHERE", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN",
        "FULL OUTER JOIN", "JOIN", "GROUP BY", "ORDER BY", "HAVING", "LIMIT",
        "UNION ALL", "UNION", "WITH",
    ]
    for kw in newline_keywords:
        result = re.sub(rf'(?<!\n)\b{re.escape(kw)}\b', f'\n{kw}', result)

    lines = [line.strip() for line in result.strip().splitlines() if line.strip()]
    return "\n".join(lines)


# ──────────────────────────────────────────────
# TOOL 2: JSON to SQL DDL Schema Generator
# ──────────────────────────────────────────────
@mcp.tool()
def json_to_ddl(table_name: str, json_sample: str) -> str:
    """
    Generate a CREATE TABLE SQL DDL statement from a JSON sample record.
    Infers data types automatically from values.
    """
    try:
        record = json.loads(json_sample)
    except json.JSONDecodeError as e:
        return f"Error parsing JSON: {e}"

    if isinstance(record, list):
        record = record[0]

    def infer_type(value: Any) -> str:
        if isinstance(value, bool):
            return "BOOLEAN"
        if isinstance(value, int):
            return "BIGINT"
        if isinstance(value, float):
            return "DOUBLE PRECISION"
        if isinstance(value, dict):
            return "JSONB"
        if isinstance(value, list):
            return "JSONB"
        if isinstance(value, str):
            if re.match(r"^\d{4}-\d{2}-\d{2}T", value):
                return "TIMESTAMP"
            if re.match(r"^\d{4}-\d{2}-\d{2}$", value):
                return "DATE"
            if re.match(r"^\d{2}:\d{2}:\d{2}$", value):
                return "TIME"
            if len(value) <= 50:
                return "VARCHAR(255)"
            return "TEXT"
        return "TEXT"

    cols = []
    for col, val in record.items():
        sql_type = infer_type(val)
        cols.append(f"    {col.lower()}    {sql_type}")

    col_defs = ",\n".join(cols)
    return (
        f"CREATE TABLE {table_name.lower()} (\n"
        f"    id    BIGSERIAL PRIMARY KEY,\n"
        f"{col_defs}\n"
        f");"
    )


# ──────────────────────────────────────────────
# TOOL 3: CSV Analyzer
# ──────────────────────────────────────────────
@mcp.tool()
def analyze_csv(csv_text: str) -> str:
    """
    Analyze a CSV string and return stats: column names, row count,
    detected types, and null counts per column.
    """
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    rows = list(reader)
    if not rows:
        return "CSV is empty or invalid."

    headers = reader.fieldnames or []
    null_counts = {h: 0 for h in headers}
    type_samples: dict[str, list] = {h: [] for h in headers}

    for row in rows:
        for h in headers:
            val = row.get(h, "").strip()
            if val == "" or val.lower() == "null":
                null_counts[h] += 1
            else:
                type_samples[h].append(val)

    def guess_type(samples: list[str]) -> str:
        if not samples:
            return "UNKNOWN"
        for s in samples[:10]:
            try:
                int(s)
                continue
            except ValueError:
                pass
            try:
                float(s)
                continue
            except ValueError:
                pass
            if re.match(r"^\d{4}-\d{2}-\d{2}", s):
                continue
            return "VARCHAR"
        for s in samples[:10]:
            try:
                float(s)
                continue
            except ValueError:
                return "VARCHAR"
        try:
            [int(s) for s in samples[:10]]
            return "BIGINT"
        except ValueError:
            pass
        try:
            [float(s) for s in samples[:10]]
            return "DOUBLE"
        except ValueError:
            pass
        return "VARCHAR"

    lines = [
        f"Rows     : {len(rows)}",
        f"Columns  : {len(headers)}",
        "",
        f"{'Column':<25} {'Type':<15} {'Nulls':>6}",
        "-" * 50,
    ]
    for h in headers:
        guessed = guess_type(type_samples[h])
        lines.append(f"{h:<25} {guessed:<15} {null_counts[h]:>6}")

    return "\n".join(lines)


# ──────────────────────────────────────────────
# TOOL 4: DBT Model Generator
# ──────────────────────────────────────────────
@mcp.tool()
def generate_dbt_model(source_name: str, table_name: str, columns: str) -> str:
    """
    Generate a basic dbt model SQL file with source reference,
    column selection, and a simple deduplication CTE.
    columns: comma-separated list of column names.
    """
    cols = [c.strip() for c in columns.split(",")]
    col_select = "\n    ,".join(cols)

    return f"""{{{{ config(materialized='table') }}}}

WITH source AS (
    SELECT *
    FROM {{{{ source('{source_name}', '{table_name}') }}}}
),

deduped AS (
    SELECT
    {col_select}
    ,ROW_NUMBER() OVER (PARTITION BY id ORDER BY updated_at DESC) AS rn
    FROM source
),

final AS (
    SELECT
    {col_select}
    FROM deduped
    WHERE rn = 1
)

SELECT * FROM final
"""


# ──────────────────────────────────────────────
# TOOL 5: Data Pipeline Config Validator
# ──────────────────────────────────────────────
@mcp.tool()
def validate_pipeline_config(config_json: str) -> str:
    """
    Validate a data pipeline JSON config.
    Checks for required fields: source, destination, schedule, transformations.
    """
    try:
        config = json.loads(config_json)
    except json.JSONDecodeError as e:
        return f"Invalid JSON: {e}"

    required_fields = ["source", "destination", "schedule"]
    issues = []
    warnings = []

    for field in required_fields:
        if field not in config:
            issues.append(f"Missing required field: '{field}'")

    if "source" in config:
        src = config["source"]
        if "type" not in src:
            issues.append("source.type is required (e.g. snowflake, s3, postgres)")
        if "connection" not in src:
            warnings.append("source.connection string is not specified")

    if "destination" in config:
        dst = config["destination"]
        if "type" not in dst:
            issues.append("destination.type is required")

    if "schedule" in config:
        schedule = config["schedule"]
        cron_pattern = r"^(\*|[0-9,\-/]+)\s+(\*|[0-9,\-/]+)\s+(\*|[0-9,\-/]+)\s+(\*|[0-9,\-/]+)\s+(\*|[0-9,\-/]+)$"
        if not re.match(cron_pattern, str(schedule)):
            warnings.append(f"schedule '{schedule}' may not be a valid cron expression")

    if "transformations" not in config:
        warnings.append("No transformations defined — pipeline will do a raw load")

    result = []
    if not issues and not warnings:
        result.append("Config is VALID — no issues found.")
    if issues:
        result.append("ERRORS:")
        result.extend(f"  ✗ {i}" for i in issues)
    if warnings:
        result.append("WARNINGS:")
        result.extend(f"  ⚠ {w}" for w in warnings)

    return "\n".join(result)


# ──────────────────────────────────────────────
# TOOL 6: Snowflake DDL Generator
# ──────────────────────────────────────────────
@mcp.tool()
def generate_snowflake_table(table_name: str, columns_json: str, clustering_keys: str = "") -> str:
    """
    Generate a Snowflake CREATE TABLE statement with optional clustering keys.
    columns_json: JSON array like [{"name": "id", "type": "NUMBER"}, ...]
    clustering_keys: comma-separated column names for CLUSTER BY clause.
    """
    try:
        columns = json.loads(columns_json)
    except json.JSONDecodeError as e:
        return f"Invalid columns JSON: {e}"

    col_defs = []
    for col in columns:
        name = col.get("name", "col")
        dtype = col.get("type", "VARCHAR")
        nullable = "" if col.get("nullable", True) else " NOT NULL"
        default = f" DEFAULT {col['default']}" if "default" in col else ""
        comment = f" COMMENT '{col['comment']}'" if "comment" in col else ""
        col_defs.append(f"    {name}    {dtype}{nullable}{default}{comment}")

    cluster_clause = ""
    if clustering_keys.strip():
        keys = ", ".join(k.strip() for k in clustering_keys.split(","))
        cluster_clause = f"\nCLUSTER BY ({keys})"

    col_block = ",\n".join(col_defs)
    return (
        f"CREATE OR REPLACE TABLE {table_name} (\n"
        f"{col_block}\n"
        f"){cluster_clause};"
    )


# ──────────────────────────────────────────────
# TOOL 7: ETL Lineage Summarizer
# ──────────────────────────────────────────────
@mcp.tool()
def summarize_etl_lineage(lineage_json: str) -> str:
    """
    Summarize an ETL data lineage JSON into a human-readable pipeline flow.
    lineage_json: JSON with 'steps' array, each having 'name', 'type', 'input', 'output'.
    """
    try:
        lineage = json.loads(lineage_json)
    except json.JSONDecodeError as e:
        return f"Invalid JSON: {e}"

    steps = lineage.get("steps", [])
    if not steps:
        return "No steps found in lineage JSON."

    lines = ["ETL Pipeline Lineage", "=" * 40]
    for i, step in enumerate(steps, 1):
        name = step.get("name", f"Step {i}")
        stype = step.get("type", "UNKNOWN").upper()
        inp = step.get("input", "N/A")
        out = step.get("output", "N/A")
        lines.append(f"\nStep {i}: {name} [{stype}]")
        lines.append(f"  Input  → {inp}")
        lines.append(f"  Output → {out}")
        if i < len(steps):
            lines.append("     ↓")

    lines.append("\n" + "=" * 40)
    lines.append(f"Total Steps: {len(steps)}")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
