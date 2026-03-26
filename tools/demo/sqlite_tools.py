from __future__ import annotations

import logging
import secrets
from typing import Any

from mcp.server.fastmcp import FastMCP

from demo_db.database import init_demo_db, db_conn, exec_sql, query_all, query_one
from utils.config import get_settings
from utils.responses import err, ok


logger = logging.getLogger("tools.demo.sqlite")


def _ok(data: Any, message: str = "OK") -> dict[str, Any]:
    return ok(data, message, max_items=get_settings().max_response_items)


# token -> user_id (SQLite-only demo; in-memory sessions are fine)
_SESSIONS: dict[str, int] = {}


def _require_user_id(token: str | None) -> int | None:
    if not token:
        return None
    return _SESSIONS.get(token)


def register(mcp: FastMCP) -> None:
    init_demo_db()

    # ----
    # User
    # ----

    @mcp.tool()
    async def create_user(name: str, email: str, password: str) -> dict[str, Any]:
        """Demo (SQLite): create user in demo.db."""
        try:
            name_v = (name or "").strip()
            email_v = (email or "").strip().lower()
            password_v = password or ""
            if not name_v:
                return err("Name is required.", None)
            if not email_v or "@" not in email_v:
                return err("Invalid email.", {"email": email})
            if not password_v.strip():
                return err("Password is required.", None)

            with db_conn() as conn:
                existing = query_one(conn, "SELECT id FROM users WHERE email = ? LIMIT 1", (email_v,))
                if existing:
                    return err("User already exists for this email.", {"email": email_v})
                cur = exec_sql(
                    conn,
                    "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                    (name_v, email_v, password_v),
                )
                user_id = int(cur.lastrowid)
                row = query_one(conn, "SELECT id, name, email FROM users WHERE id = ? LIMIT 1", (user_id,))
            logger.info("create_user user_id=%s email=%s", user_id, email_v)
            return _ok({"user": dict(row) if row else {"id": user_id, "name": name_v, "email": email_v}}, "User created.")
        except Exception as e:
            logger.exception("create_user failed")
            return err("Failed to create user.", {"error": str(e)})

    @mcp.tool()
    async def login_user(email: str, password: str) -> dict[str, Any]:
        """Demo (SQLite): login and receive a demo session token."""
        try:
            email_v = (email or "").strip().lower()
            password_v = password or ""
            with db_conn() as conn:
                row = query_one(
                    conn,
                    "SELECT id, name, email, password FROM users WHERE email = ? LIMIT 1",
                    (email_v,),
                )
            if not row or (row["password"] or "") != password_v:
                return err("Invalid email or password.", {"email": email_v})
            token = secrets.token_urlsafe(24)
            _SESSIONS[token] = int(row["id"])
            logger.info("login_user user_id=%s", row["id"])
            return _ok(
                {"token": token, "user": {"id": row["id"], "name": row["name"], "email": row["email"]}},
                "Login successful.",
            )
        except Exception as e:
            logger.exception("login_user failed")
            return err("Failed to login.", {"error": str(e)})

    # --------
    # Employee
    # --------

    @mcp.tool()
    async def add_employee(
        name: str,
        title: str,
        email: str,
        department: str,
        *,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Demo (SQLite): add employee (all fields mandatory)."""
        try:
            if not _require_user_id(token):
                return err("Unauthorized: missing or invalid token.", None)
            name_v = (name or "").strip()
            title_v = (title or "").strip()
            email_v = (email or "").strip().lower()
            department_v = (department or "").strip()
            if not name_v:
                return err("Employee name is required.", None)
            if not title_v:
                return err("Employee title is required.", None)
            if not email_v:
                return err("Employee email is required.", None)
            if not department_v:
                return err("Employee department is required.", None)
            with db_conn() as conn:
                cur = exec_sql(
                    conn,
                    "INSERT INTO employees (name, title, email, department) VALUES (?, ?, ?, ?)",
                    (name_v, title_v, email_v, department_v),
                )
                employee_id = int(cur.lastrowid)
                row = query_one(
                    conn,
                    "SELECT id, name, title, email, department FROM employees WHERE id = ? LIMIT 1",
                    (employee_id,),
                )
            logger.info("add_employee employee_id=%s", employee_id)
            return _ok(
                {
                    "employee": dict(row)
                    if row
                    else {
                        "id": employee_id,
                        "name": name_v,
                        "title": title_v,
                        "email": email_v,
                        "department": department_v,
                    }
                },
                "Employee added.",
            )
        except Exception as e:
            logger.exception("add_employee failed")
            return err("Failed to add employee.", {"error": str(e)})

    @mcp.tool()
    async def list_employees(*, token: str | None = None) -> dict[str, Any]:
        """Demo (SQLite): list employees (max 10)."""
        try:
            if not _require_user_id(token):
                return err("Unauthorized: missing or invalid token.", None)
            with db_conn() as conn:
                rows = query_all(conn, "SELECT id, name, title, email, department FROM employees ORDER BY id DESC LIMIT 10")
            logger.info("list_employees count=%d", len(rows))
            return _ok({"employees": [dict(r) for r in rows]}, "Employees listed.")
        except Exception as e:
            logger.exception("list_employees failed")
            return err("Failed to list employees.", {"error": str(e)})

    @mcp.tool()
    async def update_employee(
        employee_id: int,
        *,
        name: str | None = None,
        title: str | None = None,
        email: str | None = None,
        department: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Demo (SQLite): update employee fields."""
        try:
            if not _require_user_id(token):
                return err("Unauthorized: missing or invalid token.", None)
            if name is None and title is None and email is None and department is None:
                return err("Nothing to update. Provide name/title/email/department.", None)

            name_v = (name or "").strip() if name is not None else None
            if name is not None and not name_v:
                return err("Employee name cannot be empty.", None)
            title_v = (title or "").strip() if title is not None else None
            if title is not None and not title_v:
                return err("Employee title cannot be empty.", None)
            email_v = (email or "").strip().lower() if email is not None else None
            if email is not None and not email_v:
                return err("Employee email cannot be empty.", None)
            department_v = (department or "").strip() if department is not None else None
            if department is not None and not department_v:
                return err("Employee department cannot be empty.", None)
            with db_conn() as conn:
                row = query_one(conn, "SELECT id, name, title, email, department FROM employees WHERE id = ? LIMIT 1", (employee_id,))
                if not row:
                    return err("Employee not found.", {"employee_id": employee_id})
                fields: list[str] = []
                params: list[Any] = []
                if name is not None:
                    fields.append("name = ?")
                    params.append(name_v)
                if title is not None:
                    fields.append("title = ?")
                    params.append(title_v)
                if email is not None:
                    fields.append("email = ?")
                    params.append(email_v)
                if department is not None:
                    fields.append("department = ?")
                    params.append(department_v)
                params.append(employee_id)
                exec_sql(conn, f"UPDATE employees SET {', '.join(fields)} WHERE id = ?", params)
                updated = query_one(conn, "SELECT id, name, title, email, department FROM employees WHERE id = ? LIMIT 1", (employee_id,))
            logger.info("update_employee employee_id=%s", employee_id)
            return _ok({"employee": dict(updated) if updated else {"id": employee_id}}, "Employee updated.")
        except Exception as e:
            logger.exception("update_employee failed")
            return err("Failed to update employee.", {"error": str(e)})

    @mcp.tool()
    async def delete_employee(employee_id: int, *, token: str | None = None) -> dict[str, Any]:
        """Demo (SQLite): delete employee and unassign tasks (set employee_id NULL)."""
        try:
            if not _require_user_id(token):
                return err("Unauthorized: missing or invalid token.", None)
            with db_conn() as conn:
                row = query_one(conn, "SELECT id FROM employees WHERE id = ? LIMIT 1", (employee_id,))
                if not row:
                    return err("Employee not found.", {"employee_id": employee_id})
                exec_sql(conn, "UPDATE tasks SET employee_id = NULL WHERE employee_id = ?", (employee_id,))
                exec_sql(conn, "DELETE FROM employees WHERE id = ?", (employee_id,))
            logger.info("delete_employee employee_id=%s", employee_id)
            return _ok({"deleted_employee_id": employee_id}, "Employee deleted.")
        except Exception as e:
            logger.exception("delete_employee failed")
            return err("Failed to delete employee.", {"error": str(e)})

    # ----
    # Task
    # ----

    def _employee_id_by_name(conn, employee_name: str) -> int | None:
        name_v = (employee_name or "").strip().lower()
        if not name_v:
            return None
        row = query_one(conn, "SELECT id FROM employees WHERE LOWER(name) = ? LIMIT 1", (name_v,))
        return int(row["id"]) if row else None

    @mcp.tool()
    async def assign_task(
        title: str,
        employee_name: str,
        *,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Demo (SQLite): create task with required title and assignee name."""
        try:
            if not _require_user_id(token):
                return err("Unauthorized: missing or invalid token.", None)
            title_v = (title or "").strip()
            employee_name_v = (employee_name or "").strip()
            if not title_v:
                return err("Task title is required.", None)
            if not employee_name_v:
                return err("Employee name is required.", None)
            with db_conn() as conn:
                resolved_employee_id = _employee_id_by_name(conn, employee_name_v)
                if resolved_employee_id is None:
                    return err("Employee not found for assignment.", {"employee_name": employee_name_v})
                cur = exec_sql(conn, "INSERT INTO tasks (title, employee_id) VALUES (?, ?)", (title_v, resolved_employee_id))
                task_id = int(cur.lastrowid)
                row = query_one(conn, "SELECT id, title, employee_id FROM tasks WHERE id = ? LIMIT 1", (task_id,))
            logger.info("assign_task task_id=%s employee_id=%s employee_name=%s", task_id, resolved_employee_id, employee_name_v)
            return _ok(
                {"task": dict(row) if row else {"id": task_id, "title": title_v, "employee_id": resolved_employee_id}},
                "Task assigned.",
            )
        except Exception as e:
            logger.exception("assign_task failed")
            return err("Failed to assign task.", {"error": str(e)})

    @mcp.tool()
    async def list_tasks(*, employee_id: int | None = None, token: str | None = None) -> dict[str, Any]:
        """Demo (SQLite): list tasks (max 10)."""
        try:
            if not _require_user_id(token):
                return err("Unauthorized: missing or invalid token.", None)
            with db_conn() as conn:
                if employee_id is None:
                    rows = query_all(conn, "SELECT id, title, employee_id FROM tasks ORDER BY id DESC LIMIT 10")
                else:
                    rows = query_all(
                        conn,
                        "SELECT id, title, employee_id FROM tasks WHERE employee_id = ? ORDER BY id DESC LIMIT 10",
                        (employee_id,),
                    )
                emp_ids = sorted({int(r["employee_id"]) for r in rows if r["employee_id"] is not None})
                emp_map: dict[int, str] = {}
                if emp_ids:
                    placeholders = ",".join(["?"] * len(emp_ids))
                    emp_rows = query_all(conn, f"SELECT id, name FROM employees WHERE id IN ({placeholders})", emp_ids)
                    emp_map = {int(er["id"]): str(er["name"]) for er in emp_rows}
            logger.info("list_tasks employee_id=%s count=%d", employee_id, len(rows))
            out: list[dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                eid = d.get("employee_id")
                if eid is not None:
                    try:
                        d["employee_name"] = emp_map.get(int(eid))
                    except Exception:
                        d["employee_name"] = None
                else:
                    d["employee_name"] = None
                out.append(d)
            return _ok({"tasks": out}, "Tasks listed.")
        except Exception as e:
            logger.exception("list_tasks failed")
            return err("Failed to list tasks.", {"error": str(e)})

    @mcp.tool()
    async def update_task(
        task_id: int,
        *,
        title: str | None = None,
        employee_id: int | None = None,
        employee_name: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Demo (SQLite): update task title and/or assignment (by id or name)."""
        try:
            if not _require_user_id(token):
                return err("Unauthorized: missing or invalid token.", None)
            if title is None and employee_id is None and employee_name is None:
                return err("Nothing to update. Provide title and/or employee_id/employee_name.", None)

            title_v = title.strip() if isinstance(title, str) else None
            if title is not None and not title_v:
                return err("Task title cannot be empty.", None)

            with db_conn() as conn:
                row = query_one(conn, "SELECT id, title, employee_id FROM tasks WHERE id = ? LIMIT 1", (task_id,))
                if not row:
                    return err("Task not found.", {"task_id": task_id})
                resolved_employee_id = employee_id
                if employee_name is not None and (employee_name or "").strip():
                    resolved_employee_id = _employee_id_by_name(conn, employee_name)
                    if resolved_employee_id is None:
                        return err("Employee not found for assignment.", {"employee_name": employee_name})
                if resolved_employee_id is not None:
                    emp = query_one(conn, "SELECT id FROM employees WHERE id = ? LIMIT 1", (resolved_employee_id,))
                    if not emp:
                        return err("Employee not found for assignment.", {"employee_id": resolved_employee_id})

                if title is not None and (employee_id is not None or employee_name is not None):
                    exec_sql(conn, "UPDATE tasks SET title = ?, employee_id = ? WHERE id = ?", (title_v, resolved_employee_id, task_id))
                elif title is not None:
                    exec_sql(conn, "UPDATE tasks SET title = ? WHERE id = ?", (title_v, task_id))
                else:
                    exec_sql(conn, "UPDATE tasks SET employee_id = ? WHERE id = ?", (resolved_employee_id, task_id))

                updated = query_one(conn, "SELECT id, title, employee_id FROM tasks WHERE id = ? LIMIT 1", (task_id,))
            logger.info("update_task task_id=%s", task_id)
            return _ok({"task": dict(updated) if updated else {"id": task_id}}, "Task updated.")
        except Exception as e:
            logger.exception("update_task failed")
            return err("Failed to update task.", {"error": str(e)})

    @mcp.tool()
    async def delete_task(task_id: int, *, token: str | None = None) -> dict[str, Any]:
        """Demo (SQLite): delete task."""
        try:
            if not _require_user_id(token):
                return err("Unauthorized: missing or invalid token.", None)
            with db_conn() as conn:
                row = query_one(conn, "SELECT id FROM tasks WHERE id = ? LIMIT 1", (task_id,))
                if not row:
                    return err("Task not found.", {"task_id": task_id})
                exec_sql(conn, "DELETE FROM tasks WHERE id = ?", (task_id,))
            logger.info("delete_task task_id=%s", task_id)
            return _ok({"deleted_task_id": task_id}, "Task deleted.")
        except Exception as e:
            logger.exception("delete_task failed")
            return err("Failed to delete task.", {"error": str(e)})

    # -----------------------
    # Back-compat demo aliases
    # -----------------------
    # Keep the previously-added `demo_*` tool names working by delegating.

    @mcp.tool()
    async def demo_create_user(name: str, email: str, password: str) -> dict[str, Any]:
        return await create_user(name=name, email=email, password=password)

    @mcp.tool()
    async def demo_login_user(email: str, password: str) -> dict[str, Any]:
        return await login_user(email=email, password=password)

    @mcp.tool()
    async def demo_add_employee(name: str, title: str | None = None, email: str | None = None, department: str | None = None, *, token: str | None = None) -> dict[str, Any]:
        if not title or not title.strip():
            return err("Title is required.", None)
        if not email or not email.strip():
            return err("Email is required.", None)
        if not department or not department.strip():
            return err("Department is required.", None)
        return await add_employee(
            name=name,
            title=title,
            email=email,
            department=department,
            token=token,
        )

    @mcp.tool()
    async def demo_list_employees(*, token: str | None = None) -> dict[str, Any]:
        return await list_employees(token=token)

    @mcp.tool()
    async def demo_update_employee(employee_id: str, *, name: str | None = None, title: str | None = None, email: str | None = None, department: str | None = None, token: str | None = None) -> dict[str, Any]:
        try:
            return await update_employee(
                employee_id=int(employee_id),
                name=name,
                title=title,
                email=email,
                department=department,
                token=token,
            )
        except ValueError:
            return err("Invalid employee_id.", {"employee_id": employee_id})

    @mcp.tool()
    async def demo_delete_employee(employee_id: str, *, token: str | None = None) -> dict[str, Any]:
        try:
            return await delete_employee(employee_id=int(employee_id), token=token)
        except ValueError:
            return err("Invalid employee_id.", {"employee_id": employee_id})

    @mcp.tool()
    async def demo_assign_task(
        title: str,
        *,
        employee_name: str | None = None,
        description: str | None = None,
        employee_id: str | None = None,
        due_date: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        # Back-compat wrapper: prefer employee_name; employee_id path retained for older clients.
        _ = (description, due_date)
        if employee_name and employee_name.strip():
            return await assign_task(title=title, employee_name=employee_name.strip(), token=token)
        if employee_id and employee_id.strip():
            try:
                emp_id = int(employee_id)
            except ValueError:
                return err("Invalid employee_id.", {"employee_id": employee_id})
            with db_conn() as conn:
                row = query_one(conn, "SELECT name FROM employees WHERE id = ? LIMIT 1", (emp_id,))
            if not row:
                return err("Employee not found for assignment.", {"employee_id": emp_id})
            return await assign_task(title=title, employee_name=str(row["name"]), token=token)
        return err("Employee name is required.", None)

    @mcp.tool()
    async def demo_list_tasks(*, status: str | None = None, employee_id: str | None = None, token: str | None = None) -> dict[str, Any]:
        _ = status
        emp_id: int | None = None
        if employee_id is not None and str(employee_id).strip():
            try:
                emp_id = int(employee_id)
            except ValueError:
                return err("Invalid employee_id.", {"employee_id": employee_id})
        return await list_tasks(employee_id=emp_id, token=token)

    @mcp.tool()
    async def demo_update_task(task_id: str, *, title: str | None = None, description: str | None = None, status: str | None = None, employee_id: str | None = None, due_date: str | None = None, token: str | None = None) -> dict[str, Any]:
        _ = (description, status, due_date)
        emp_id: int | None = None
        if employee_id is not None and str(employee_id).strip():
            try:
                emp_id = int(employee_id)
            except ValueError:
                return err("Invalid employee_id.", {"employee_id": employee_id})
        try:
            return await update_task(task_id=int(task_id), title=title, employee_id=emp_id, token=token)
        except ValueError:
            return err("Invalid task_id.", {"task_id": task_id})

    @mcp.tool()
    async def demo_delete_task(task_id: str, *, token: str | None = None) -> dict[str, Any]:
        try:
            return await delete_task(task_id=int(task_id), token=token)
        except ValueError:
            return err("Invalid task_id.", {"task_id": task_id})

