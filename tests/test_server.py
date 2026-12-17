"""Tests for the 7 MCP tools. No network and no API key needed."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.server import (  # noqa: E402
    analyze_csv,
    format_sql,
    generate_dbt_model,
    generate_snowflake_table,
    json_to_ddl,
    main,
    summarize_etl_lineage,
    validate_pipeline_config,
)


def test_main_is_callable():
    assert callable(main)


# format_sql
def test_format_sql_basic():
    out = format_sql("select id, name from users where status = 'active'")
    assert out == "SELECT id, name\nFROM users\nWHERE status = 'active'"


def test_format_sql_keeps_string_literals():
    out = format_sql("select id from t where note = 'from where select'")
    assert "'from where select'" in out
    assert out.count("FROM") == 1


def test_format_sql_keeps_left_join_together():
    out = format_sql(
        "select a from t left join u on t.id = u.id union all select b from v"
    )
    assert "LEFT JOIN u" in out
    assert "UNION ALL" in out
    assert "\nLEFT\n" not in out


def test_format_sql_empty():
    assert format_sql("  ").startswith("Error")


# json_to_ddl
def test_json_to_ddl_with_id():
    out = json_to_ddl("users", '{"id": 1, "name": "Nikhil", "joined": "2024-01-15"}')
    assert out.count("id ") == 1
    assert "id    BIGINT PRIMARY KEY" in out
    assert "joined    DATE" in out


def test_json_to_ddl_adds_id_when_missing():
    out = json_to_ddl("users", '{"name": "Nikhil"}')
    assert "id    BIGSERIAL PRIMARY KEY" in out


def test_json_to_ddl_list_merges_fields():
    out = json_to_ddl("t", '[{"id": 1}, {"id": 2, "email": "a@b.com"}]')
    assert "email" in out


def test_json_to_ddl_bad_input():
    assert json_to_ddl("t", "[]").startswith("Error")
    assert json_to_ddl("t", "42").startswith("Error")
    assert json_to_ddl("t", "not json").startswith("Error")
    assert json_to_ddl("bad name!", '{"id": 1}').startswith("Error")


# analyze_csv
def test_analyze_csv_types_and_nulls():
    out = analyze_csv("id,name,joined,amount\n1,Nikhil,2024-01-15,10.5\n2,,2024-01-16,\n")
    assert "Rows     : 2" in out
    assert "DATE" in out
    assert "DOUBLE" in out


def test_analyze_csv_header_only():
    out = analyze_csv("a,b,c")
    assert "Rows     : 0" in out
    assert "UNKNOWN" in out


def test_analyze_csv_missing_fields():
    out = analyze_csv("a,b\n1\n2,3")
    assert "Rows     : 2" in out


def test_analyze_csv_empty():
    assert analyze_csv("").startswith("Error")


# generate_dbt_model
def test_dbt_model_with_id_and_updated_at():
    out = generate_dbt_model("raw", "orders", "id, amount, updated_at")
    assert "PARTITION BY id ORDER BY updated_at DESC" in out
    assert "source('raw', 'orders')" in out


def test_dbt_model_without_id():
    out = generate_dbt_model("raw", "orders", "customer_id, amount")
    assert "PARTITION BY customer_id" in out
    assert "PARTITION BY id" not in out


def test_dbt_model_bad_input():
    assert generate_dbt_model("raw", "orders", "").startswith("Error")
    assert generate_dbt_model("raw", "orders", "id, bad-name").startswith("Error")


# validate_pipeline_config
def test_validate_config_valid():
    config = (
        '{"source": {"type": "s3", "connection": "s3://bucket"},'
        ' "destination": {"type": "snowflake"}, "schedule": "0 2 * * *",'
        ' "transformations": ["clean"]}'
    )
    assert "VALID" in validate_pipeline_config(config)


def test_validate_config_missing_fields():
    out = validate_pipeline_config("{}")
    assert "Missing required field: 'source'" in out


def test_validate_config_non_object():
    assert "must be a JSON object" in validate_pipeline_config("[]")
    out = validate_pipeline_config(
        '{"source": "s3", "destination": {"type": "s3"}, "schedule": "0 2 * * *"}'
    )
    assert "source must be a JSON object" in out


def test_validate_config_cron_ranges():
    base = (
        '{{"source": {{"type": "s3", "connection": "x"}},'
        ' "destination": {{"type": "s3"}}, "schedule": "{schedule}",'
        ' "transformations": ["clean"]}}'
    )
    assert "not a valid cron" in validate_pipeline_config(
        base.format(schedule="99 99 99 99 99")
    )
    assert "VALID" in validate_pipeline_config(base.format(schedule="*/15 2 * * MON-FRI"))


# generate_snowflake_table
def test_snowflake_table_basic():
    out = generate_snowflake_table(
        "orders",
        '[{"name": "id", "type": "NUMBER", "nullable": false},'
        ' {"name": "created_at", "type": "TIMESTAMP_NTZ"}]',
        "created_at",
    )
    assert "id    NUMBER NOT NULL" in out
    assert "CLUSTER BY (created_at)" in out


def test_snowflake_table_escapes_comment_quotes():
    out = generate_snowflake_table(
        "t", '[{"name": "a", "type": "VARCHAR", "comment": "it\'s ok"}]'
    )
    assert "it''s ok" in out


def test_snowflake_table_bad_input():
    assert generate_snowflake_table("t", "[]").startswith("Error")
    assert generate_snowflake_table("t", '["x"]').startswith("Error")
    assert generate_snowflake_table(
        "t", '[{"name": "a", "type": "VARCHAR"}]', "missing"
    ).startswith("Error")


# summarize_etl_lineage
def test_lineage_summary():
    out = summarize_etl_lineage(
        '{"steps": [{"name": "Load", "type": "extract",'
        ' "input": "s3", "output": "raw"},'
        ' {"name": "Clean", "type": "transform",'
        ' "input": "raw", "output": "clean"}]}'
    )
    assert "Total Steps: 2" in out
    assert "Step 1: Load [EXTRACT]" in out


def test_lineage_bad_input():
    assert summarize_etl_lineage('{"steps": "x"}').startswith("Error")
    assert summarize_etl_lineage('{"steps": ["x"]}').startswith("Error")
    assert "No steps" in summarize_etl_lineage("{}")


def test_lineage_non_string_type():
    out = summarize_etl_lineage('{"steps": [{"name": "a", "type": 3}]}')
    assert "Step 1: a [3]" in out
