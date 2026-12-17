"""Run a few tools directly, with no MCP client and no API key.

Useful as a smoke check in CI and as a quick look at real output.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.server import analyze_csv, format_sql, json_to_ddl  # noqa: E402


def main() -> None:
    print("format_sql")
    print(format_sql(
        "select id, name from users left join orders "
        "on users.id = orders.user_id where status = 'from where select'"
    ))
    print()
    print("json_to_ddl")
    print(json_to_ddl(
        "users",
        '{"id": 1, "name": "Nikhil", "salary": 95000.0, "joined": "2024-01-15"}',
    ))
    print()
    print("analyze_csv")
    print(analyze_csv(
        "id,name,joined,amount\n"
        "1,Nikhil,2024-01-15,10.5\n"
        "2,,2024-01-16,20.0\n"
        "3,Asha,2024-01-17,\n"
    ))


if __name__ == "__main__":
    main()
