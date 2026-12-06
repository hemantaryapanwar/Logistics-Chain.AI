"""Shared SQL Server connection helpers."""
import os
import urllib.parse
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

HOST = os.getenv("SQL_SERVER_HOST", "localhost")
PORT = os.getenv("SQL_SERVER_PORT", "1433")
DATABASE = os.getenv("SQL_DATABASE", "LogisticsDB")


def get_engine(user: str, password: str, database: str = DATABASE, autocommit: bool = False):
    conn_str = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={HOST},{PORT};DATABASE={database};UID={user};PWD={password};"
        "Encrypt=no;TrustServerCertificate=yes;"
    )
    kwargs = {"fast_executemany": True}
    if autocommit:
        kwargs["isolation_level"] = "AUTOCOMMIT"
    return create_engine(f"mssql+pyodbc:///?odbc_connect={urllib.parse.quote_plus(conn_str)}", **kwargs)


def admin_engine(database: str = DATABASE, autocommit: bool = False):
    return get_engine(os.environ["SQL_ADMIN_USER"], os.environ["SQL_ADMIN_PASSWORD"], database, autocommit)


def agent_engine():
    return get_engine(os.getenv("SQL_AGENT_USER", "USR_FDE_RO"), os.environ["SQL_AGENT_PASSWORD"])
