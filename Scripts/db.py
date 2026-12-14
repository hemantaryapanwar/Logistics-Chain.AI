"""Shared SQL Server connection helpers.

SQL_PLATFORM selects the target:
  LOCAL (default): the Docker SQL Server from docker-compose.yml, unencrypted.
  AZURE: Azure SQL Database. Encrypted with certificate validation, and a 120 s login
         timeout because a serverless (free offer) database can take a minute to resume.
"""
import os
import urllib.parse
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

PLATFORM = os.getenv("SQL_PLATFORM", "LOCAL").strip().upper()
IS_AZURE = PLATFORM == "AZURE"
HOST = os.getenv("SQL_SERVER_HOST", "localhost")
PORT = os.getenv("SQL_SERVER_PORT", "1433")
DATABASE = os.getenv("SQL_DATABASE", "LogisticsDB")


def get_engine(user: str, password: str, database: str = DATABASE, autocommit: bool = False):
    if IS_AZURE:
        tls = "Encrypt=yes;TrustServerCertificate=no;"
    else:
        tls = "Encrypt=no;TrustServerCertificate=yes;"
    conn_str = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={HOST},{PORT};DATABASE={database};UID={user};PWD={password};{tls}"
    )
    kwargs = {"fast_executemany": True, "pool_pre_ping": True}
    if IS_AZURE:
        # Login timeout in seconds. The ODBC driver ignores "Connection Timeout=" in the
        # connection string; pyodbc's timeout argument is what sets SQL_ATTR_LOGIN_TIMEOUT.
        # The default (~15 s) is shorter than a free-offer database takes to resume.
        kwargs["connect_args"] = {"timeout": 120}
    if autocommit:
        kwargs["isolation_level"] = "AUTOCOMMIT"
    return create_engine(f"mssql+pyodbc:///?odbc_connect={urllib.parse.quote_plus(conn_str)}", **kwargs)


def admin_engine(database: str = DATABASE, autocommit: bool = False):
    return get_engine(os.environ["SQL_ADMIN_USER"], os.environ["SQL_ADMIN_PASSWORD"], database, autocommit)


def agent_engine():
    return get_engine(os.getenv("SQL_AGENT_USER", "USR_FDE_RO"), os.environ["SQL_AGENT_PASSWORD"])
