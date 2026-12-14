"""Apply setup_security_and_view.sql with the admin login (local SQL Server or Azure SQL).

Replaces sqlcmd, which the app image and the Oracle VM do not have:
fills in $(DB), $(AGENT_USER), $(AGENT_PASSWORD) and runs each GO-separated batch.
Run from the repo root: python Scripts/apply_sql_setup.py
"""
import os
import re

from db import DATABASE, PROJECT_ROOT, admin_engine

SQL_FILE = PROJECT_ROOT / "Scripts" / "setup_security_and_view.sql"


def main():
    agent_user = os.getenv("SQL_AGENT_USER", "USR_FDE_RO")
    if not re.fullmatch(r"\w+", agent_user):
        raise ValueError("SQL_AGENT_USER may contain only letters, digits and underscores.")
    variables = {
        "DB": DATABASE,
        "AGENT_USER": agent_user,
        # The password sits inside a string literal that is itself inside EXEC('...'),
        # so each single quote must be doubled twice.
        "AGENT_PASSWORD": os.environ["SQL_AGENT_PASSWORD"].replace("'", "''''"),
    }
    script = re.sub(r"\$\((\w+)\)", lambda m: variables[m.group(1)], SQL_FILE.read_text(encoding="utf-8"))
    batches = [b.strip() for b in re.split(r"^\s*GO\s*$", script, flags=re.MULTILINE | re.IGNORECASE)]

    with admin_engine(autocommit=True).connect() as conn:
        for batch in filter(None, batches):
            conn.exec_driver_sql(batch)  # raw: a ':' in a password is not a bind param
    print(f"✅ View, agent user [{agent_user}] and audit table ready in {DATABASE}.")


if __name__ == "__main__":
    main()
