from __future__ import annotations

import logging
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator


logger = logging.getLogger("demo_db")


@dataclass(frozen=True)
class DemoDB:
    db_path: Path

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # Keep it simple + safe. WAL improves concurrency for multi-step demos.
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        return conn


def _project_root() -> Path:
    # demo_db/database.py -> project root is parent of demo_db
    return Path(__file__).resolve().parents[1]


def get_demo_db() -> DemoDB:
    db_dir = _project_root() / "demo_db"
    db_dir.mkdir(parents=True, exist_ok=True)
    return DemoDB(db_path=db_dir / "demo.db")


@contextmanager
def db_conn() -> Iterator[sqlite3.Connection]:
    db = get_demo_db()
    conn = db.connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def exec_sql(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
    logger.info("sql_exec sql=%s params=%s", _one_line(sql), list(params)[:10])
    return conn.execute(sql, tuple(params))


def query_all(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
    logger.info("sql_query_all sql=%s params=%s", _one_line(sql), list(params)[:10])
    cur = conn.execute(sql, tuple(params))
    return cur.fetchall()


def query_one(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
    logger.info("sql_query_one sql=%s params=%s", _one_line(sql), list(params)[:10])
    cur = conn.execute(sql, tuple(params))
    return cur.fetchone()


def init_demo_db() -> None:
    """
    Create tables if missing and seed sample data if empty.
    Safe to call multiple times.
    """
    with db_conn() as conn:
        exec_sql(
            conn,
            """
            CREATE TABLE IF NOT EXISTS users (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT,
              email TEXT,
              password TEXT
            )
            """,
        )
        exec_sql(
            conn,
            """
            CREATE TABLE IF NOT EXISTS employees (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT
            )
            """,
        )
        exec_sql(
            conn,
            """
            CREATE TABLE IF NOT EXISTS tasks (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              title TEXT,
              employee_id INTEGER
            )
            """,
        )

        # Lightweight migration: add employee profile fields if missing.
        _ensure_column(conn, "employees", "title", "TEXT")
        _ensure_column(conn, "employees", "email", "TEXT")
        _ensure_column(conn, "employees", "department", "TEXT")
        _ensure_column(conn, "employees", "mobile", "TEXT")

        u_count = query_one(conn, "SELECT COUNT(1) AS n FROM users")
        e_count = query_one(conn, "SELECT COUNT(1) AS n FROM employees")
        t_count = query_one(conn, "SELECT COUNT(1) AS n FROM tasks")
        if (u_count["n"] if u_count else 0) == 0:
            exec_sql(
                conn,
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                ("Demo Admin", "admin@demo.local", "admin123"),
            )
            exec_sql(
                conn,
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                ("Demo Manager", "manager@demo.local", "manager123"),
            )
        if (e_count["n"] if e_count else 0) == 0:
            exec_sql(
                conn,
                "INSERT INTO employees (name, title, email, department, mobile) VALUES (?, ?, ?, ?, ?)",
                ("Ava Patel", "HR Specialist", "ava.patel@demo.local", "HR", "+1-555-0101"),
            )
            exec_sql(
                conn,
                "INSERT INTO employees (name, title, email, department, mobile) VALUES (?, ?, ?, ?, ?)",
                ("Noah Kim", "Office Coordinator", "noah.kim@demo.local", "Operations", "+1-555-0102"),
            )
        if (t_count["n"] if t_count else 0) == 0:
            # tasks.employee_id is optional; seed with assignments.
            exec_sql(conn, "INSERT INTO tasks (title, employee_id) VALUES (?, ?)", ("Prepare onboarding packet", 1))
            exec_sql(conn, "INSERT INTO tasks (title, employee_id) VALUES (?, ?)", ("Restock pantry supplies", 2))


def _one_line(sql: str) -> str:
    return " ".join((sql or "").strip().split())


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_type: str) -> None:
    """
    Add a column to an existing table if it doesn't exist.
    SQLite supports simple ADD COLUMN (no IF NOT EXISTS until newer versions).
    """
    info = query_all(conn, f"PRAGMA table_info({table})")
    cols = {str(r["name"]) for r in info}
    if column in cols:
        return
    exec_sql(conn, f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")

