"""
Claude MCP Data Engineer Server.

A Model Context Protocol server with 7 tools for common data
engineering tasks. It runs over stdio, so an MCP client such as
Claude Desktop starts it on demand. No API key is needed.
"""

import csv
import io
import json
import re
from typing import Any

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Data Engineer MCP Server")

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
QUALIFIED_IDENTIFIER = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*){0,2}$"
)


def _valid_table_name(name: str) -> bool:
    return bool(QUALIFIED_IDENTIFIER.match(name.strip()))


def _quote_identifier(name: str) -> str:
    if IDENTIFIER.match(name):
        return name.lower()
    return '"' + name.replace('"', '""') + '"'


# Tool 1: SQL formatter
@mcp.tool()
def format_sql(sql: str) -> str:
    """Format a SQL query with keyword capitalization and line breaks.

    String literals, quoted identifiers, and comments are left as
    they are. Only the SQL around them is reformatted.
    """
    if not sql or not sql.strip():
        return "Error: SQL is empty."

    # Protect literals, quoted identifiers, and comments first, so a
    # keyword inside a string value is never rewritten.
    protected: list[str] = []

    def stash(match: re.Match) -> str:
        protected.append(match.group(0))
        return f"\x00{len(protected) - 1}\x00"

    result = re.sub(
        r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|`[^`]*`|--[^\n]*|/\*.*?\*/",
        stash,
        sql.strip(),
        flags=re.DOTALL,
    )

    keywords = [
        "FULL OUTER JOIN", "INSERT INTO", "DELETE FROM", "CREATE TABLE",
        "DROP TABLE", "ALTER TABLE", "IS NOT NULL", "PARTITION BY",
        "LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "GROUP BY", "ORDER BY",
        "UNION ALL", "IS NULL", "ROW_NUMBER", "DENSE_RANK", "SELECT",
        "FROM", "WHERE", "JOIN", "ON", "HAVING", "LIMIT", "VALUES",
        "UPDATE", "SET", "WITH", "UNION", "EXCEPT", "INTERSECT", "AND",
        "OR", "NOT", "IN", "EXISTS", "BETWEEN", "LIKE", "AS", "DISTINCT",
        "CASE", "WHEN", "THEN", "ELSE", "END", "COUNT", "SUM", "AVG",
        "MIN", "MAX", "COALESCE", "NULLIF", "CAST", "CONVERT", "OVER",
        "RANK", "LAG", "LEAD",
    ]
    keyword_pattern = re.compile(
        r"\b(" + "|".join(re.escape(k) for k in keywords) + r")\b",
        flags=re.IGNORECASE,
    )
    result = keyword_pattern.sub(lambda m: m.group(1).upper(), result)

    # One pass, longest phrases first, so LEFT JOIN stays together
    # instead of splitting into LEFT on one line and JOIN on the next.
    newline_keywords = [
        "FULL OUTER JOIN", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN",
        "GROUP BY", "ORDER BY", "UNION ALL", "SELECT", "FROM", "WHERE",
        "JOIN", "HAVING", "LIMIT", "UNION", "WITH",
    ]
    newline_pattern = re.compile(
        r"\s*\b(" + "|".join(re.escape(k) for k in newline_keywords) + r")\b"
    )
    result = newline_pattern.sub(lambda m: f"\n{m.group(1)}", result)

    lines = [line.strip() for line in result.strip().splitlines() if line.strip()]
    formatted = "\n".join(lines)
    for index, original in enumerate(protected):
        formatted = formatted.replace(f"\x00{index}\x00", original)
    return formatted


# Tool 2: JSON to SQL DDL
@mcp.tool()
def json_to_ddl(table_name: str, json_sample: str) -> str:
    """Generate a CREATE TABLE statement from a JSON sample.

    Accepts one JSON object or a list of objects. Types are inferred
    from the values. If the sample already has an id column, that
    column becomes the primary key instead of adding a second one.
    """
    if not _valid_table_name(table_name):
        return f"Error: '{table_name}' is not a valid table name."
    try:
        parsed = json.loads(json_sample)
    except json.JSONDecodeError as e:
        return f"Error parsing JSON: {e}"

    if isinstance(parsed, list):
        if not parsed:
            return "Error: JSON list is empty, so there is no record to infer from."
        records = parsed
    else:
        records = [parsed]
    if not all(isinstance(r, dict) for r in records):
        return "Error: JSON sample must be an object or a list of objects."
    if not any(records):
        return "Error: JSON sample has no fields."

    def infer_type(value: Any) -> str:
        if isinstance(value, bool):
            return "BOOLEAN"
        if isinstance(value, int):
            return "BIGINT"
        if isinstance(value, float):
            return "DOUBLE PRECISION"
        if isinstance(value, (dict, list)):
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

    # Merge fields across records, in first seen order, and infer
    # each type from the first non null value.
    columns: dict[str, Any] = {}
    for record in records:
        for col, val in record.items():
            if col not in columns or (columns[col] is None and val is not None):
                columns[col] = val

    has_id = any(col.lower() == "id" for col in columns)
    col_defs = []
    if not has_id:
        col_defs.append("    id    BIGSERIAL PRIMARY KEY")
    for col, val in columns.items():
        sql_type = infer_type(val)
        suffix = " PRIMARY KEY" if col.lower() == "id" else ""
        col_defs.append(f"    {_quote_identifier(col)}    {sql_type}{suffix}")

    return (
        f"CREATE TABLE {table_name.strip().lower()} (\n"
        + ",\n".join(col_defs)
        + "\n);"
    )


# Tool 3: CSV analyzer
@mcp.tool()
def analyze_csv(csv_text: str) -> str:
    """Analyze CSV text and return row count, column types, and nulls."""
    if not csv_text or not csv_text.strip():
        return "Error: CSV text is empty."

    reader = csv.DictReader(io.StringIO(csv_text.strip().lstrip("\ufeff")))
    headers = [h for h in (reader.fieldnames or []) if h is not None]
    if not headers:
        return "Error: CSV has no header row."
    rows = list(reader)

    null_counts = {h: 0 for h in headers}
    samples: dict[str, list[str]] = {h: [] for h in headers}
    for row in rows:
        for h in headers:
            raw = row.get(h)
            val = raw.strip() if isinstance(raw, str) else ""
            if val == "" or val.lower() == "null":
                null_counts[h] += 1
            else:
                samples[h].append(val)

    def guess_type(values: list[str]) -> str:
        if not values:
            return "UNKNOWN"
        checks = [
            ("BOOLEAN", lambda s: s.lower() in ("true", "false")),
            ("BIGINT", lambda s: _is_int(s)),
            ("DOUBLE", lambda s: _is_float(s)),
            ("TIMESTAMP", lambda s: bool(re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", s))),
            ("DATE", lambda s: bool(re.match(r"^\d{4}-\d{2}-\d{2}$", s))),
        ]
        for type_name, check in checks:
            if all(check(s) for s in values):
                return type_name
        return "VARCHAR"

    lines = [
        f"Rows     : {len(rows)}",
        f"Columns  : {len(headers)}",
        "",
        f"{'Column':<25} {'Type':<15} {'Nulls':>6}",
        "-" * 50,
    ]
    for h in headers:
        lines.append(f"{h:<25} {guess_type(samples[h]):<15} {null_counts[h]:>6}")
    return "\n".join(lines)


def _is_int(value: str) -> bool:
    try:
        int(value)
        return True
    except ValueError:
        return False


def _is_float(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


# Tool 4: dbt model generator
@mcp.tool()
def generate_dbt_model(source_name: str, table_name: str, columns: str) -> str:
    """Generate a basic dbt model with a source and a dedup step.

    columns is a comma separated list. Dedup partitions by id when
    id is in the list, otherwise by the first column. It orders by
    updated_at or created_at when either is present.
    """
    if not IDENTIFIER.match(source_name.strip()):
        return f"Error: '{source_name}' is not a valid source name."
    if not IDENTIFIER.match(table_name.strip()):
        return f"Error: '{table_name}' is not a valid table name."
    cols = []
    for col in columns.split(","):
        col = col.strip()
        if col and col not in cols:
            cols.append(col)
    if not cols:
        return "Error: columns list is empty."
    bad = [c for c in cols if not IDENTIFIER.match(c)]
    if bad:
        return f"Error: invalid column name(s): {', '.join(bad)}"

    partition_key = "id" if "id" in cols else cols[0]
    order_key = next(
        (c for c in ("updated_at", "created_at") if c in cols), partition_key
    )
    col_select = "\n    , ".join(cols)

    return f"""{{{{ config(materialized='table') }}}}

WITH source AS (
    SELECT *
    FROM {{{{ source('{source_name.strip()}', '{table_name.strip()}') }}}}
),

deduped AS (
    SELECT
    {col_select}
    , ROW_NUMBER() OVER (
        PARTITION BY {partition_key} ORDER BY {order_key} DESC
      ) AS rn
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


# Tool 5: pipeline config validator
@mcp.tool()
def validate_pipeline_config(config_json: str) -> str:
    """Validate a data pipeline JSON config.

    Checks required fields, source and destination shape, and that
    the schedule is a cron expression with in range values.
    """
    try:
        config = json.loads(config_json)
    except json.JSONDecodeError as e:
        return f"Invalid JSON: {e}"
    if not isinstance(config, dict):
        return "ERRORS:\n  Config must be a JSON object."

    issues = []
    warnings = []

    for field in ("source", "destination", "schedule"):
        if field not in config:
            issues.append(f"Missing required field: '{field}'")

    for field in ("source", "destination"):
        if field in config:
            section = config[field]
            if not isinstance(section, dict):
                issues.append(f"{field} must be a JSON object")
                continue
            if not str(section.get("type", "")).strip():
                issues.append(f"{field}.type is required (for example snowflake, s3, postgres)")
            if field == "source" and "connection" not in section:
                warnings.append("source.connection string is not specified")

    if "schedule" in config:
        schedule = config["schedule"]
        if not isinstance(schedule, str) or not _valid_cron(schedule):
            issues.append(f"schedule '{schedule}' is not a valid cron expression")

    if "transformations" not in config:
        warnings.append("No transformations defined, so the pipeline will do a raw load")
    elif not isinstance(config["transformations"], list):
        issues.append("transformations must be a list")
    elif not config["transformations"]:
        warnings.append("Transformations list is empty, so the pipeline will do a raw load")

    if not issues and not warnings:
        return "Config is VALID. No issues found."
    result = []
    if issues:
        result.append("ERRORS:")
        result.extend(f"  {i}" for i in issues)
    if warnings:
        result.append("WARNINGS:")
        result.extend(f"  {w}" for w in warnings)
    return "\n".join(result)


def _valid_cron(expression: str) -> bool:
    fields = expression.strip().split()
    if len(fields) != 5:
        return False
    ranges = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
    names = [
        {},
        {},
        {},
        {m: i + 1 for i, m in enumerate(
            ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
             "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"])},
        {d: i for i, d in enumerate(
            ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"])},
    ]
    for field, (low, high), name_map in zip(fields, ranges, names):
        for part in field.split(","):
            if not part:
                return False
            base, slash, step = part.partition("/")
            if slash and (not step.isdigit() or int(step) == 0):
                return False
            if base == "*":
                continue
            bounds = base.split("-")
            if len(bounds) > 2:
                return False
            for bound in bounds:
                value = name_map.get(bound.upper())
                if value is None:
                    if not bound.isdigit():
                        return False
                    value = int(bound)
                if not low <= value <= high:
                    return False
    return True


# Tool 6: Snowflake DDL generator
@mcp.tool()
def generate_snowflake_table(
    table_name: str, columns_json: str, clustering_keys: str = ""
) -> str:
    """Generate a Snowflake CREATE TABLE statement.

    columns_json is a JSON array like
    [{"name": "id", "type": "NUMBER"}, ...]. clustering_keys is a
    comma separated list of column names for the CLUSTER BY clause.
    """
    if not _valid_table_name(table_name):
        return f"Error: '{table_name}' is not a valid table name."
    try:
        columns = json.loads(columns_json)
    except json.JSONDecodeError as e:
        return f"Invalid columns JSON: {e}"
    if not isinstance(columns, list) or not columns:
        return "Error: columns_json must be a non empty JSON array."

    type_pattern = re.compile(
        r"^[A-Za-z][A-Za-z0-9_ ]*(\(\d+(,\s*\d+)?\))?$"
    )
    col_defs = []
    col_names = []
    for col in columns:
        if not isinstance(col, dict):
            return "Error: each column must be a JSON object with name and type."
        name = str(col.get("name", "")).strip()
        dtype = str(col.get("type", "")).strip()
        if not IDENTIFIER.match(name):
            return f"Error: '{name}' is not a valid column name."
        if not type_pattern.match(dtype):
            return f"Error: '{dtype}' is not a valid column type."
        col_names.append(name)
        nullable = "" if col.get("nullable", True) else " NOT NULL"
        default = ""
        if "default" in col:
            raw_default = col["default"]
            if isinstance(raw_default, bool):
                default = f" DEFAULT {str(raw_default).upper()}"
            elif isinstance(raw_default, (int, float)):
                default = f" DEFAULT {raw_default}"
            elif isinstance(raw_default, str):
                default = " DEFAULT '" + raw_default.replace("'", "''") + "'"
            else:
                return f"Error: default for column '{name}' must be a string, number, or boolean."
        comment = ""
        if "comment" in col:
            comment = " COMMENT '" + str(col["comment"]).replace("'", "''") + "'"
        col_defs.append(f"    {name}    {dtype.upper()}{nullable}{default}{comment}")

    cluster_clause = ""
    if clustering_keys.strip():
        keys = [k.strip() for k in clustering_keys.split(",") if k.strip()]
        bad = [k for k in keys if k not in col_names]
        if bad:
            return f"Error: clustering key(s) not in column list: {', '.join(bad)}"
        cluster_clause = f"\nCLUSTER BY ({', '.join(keys)})"

    return (
        f"CREATE OR REPLACE TABLE {table_name.strip()} (\n"
        + ",\n".join(col_defs)
        + f"\n){cluster_clause};"
    )


# Tool 7: ETL lineage summarizer
@mcp.tool()
def summarize_etl_lineage(lineage_json: str) -> str:
    """Summarize ETL lineage JSON into a readable pipeline flow.

    lineage_json is a JSON object with a steps array. Each step has
    name, type, input, and output.
    """
    try:
        lineage = json.loads(lineage_json)
    except json.JSONDecodeError as e:
        return f"Invalid JSON: {e}"
    if not isinstance(lineage, dict):
        return "Error: lineage JSON must be an object with a steps array."

    steps = lineage.get("steps", [])
    if not isinstance(steps, list):
        return "Error: steps must be an array."
    if not steps:
        return "No steps found in lineage JSON."
    if not all(isinstance(s, dict) for s in steps):
        return "Error: each step must be a JSON object."

    lines = ["ETL Pipeline Lineage", "=" * 40]
    for i, step in enumerate(steps, 1):
        name = str(step.get("name", f"Step {i}"))
        stype = str(step.get("type", "UNKNOWN")).upper()
        inp = str(step.get("input", "N/A"))
        out = str(step.get("output", "N/A"))
        lines.append(f"\nStep {i}: {name} [{stype}]")
        lines.append(f"  Input  -> {inp}")
        lines.append(f"  Output -> {out}")
        if i < len(steps):
            lines.append("     |")
            lines.append("     v")

    lines.append("\n" + "=" * 40)
    lines.append(f"Total Steps: {len(steps)}")
    return "\n".join(lines)


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
