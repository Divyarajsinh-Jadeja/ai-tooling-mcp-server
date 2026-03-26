from __future__ import annotations

import logging
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from tools.demo.store import STORES, DemoEmployee, DemoTask, DemoUser, TaskStatus, seed_demo_data
from utils.config import get_settings
from utils.responses import err, ok


logger = logging.getLogger("tools.demo")


def _ok(data: Any, message: str = "OK") -> dict[str, Any]:
    return ok(data, message, max_items=get_settings().max_response_items)


def _require_token(token: str | None) -> str | None:
    user_id = STORES.require_session(token)
    return user_id


def register(mcp: FastMCP) -> None:
    seed_demo_data()

    @mcp.tool()
    async def demo_create_user(name: str, email: str, password: str) -> dict[str, Any]:
        """
        Demo: create an in-memory user account.

        Notes:
        - This does NOT hit the real backend.
        - Password is stored in-memory in plaintext (demo-only).
        """
        email_norm = (email or "").strip().lower()
        if not email_norm or "@" not in email_norm:
            return err("Invalid email.", {"email": email})
        if STORES.user_by_email(email_norm):
            return err("User already exists for this email.", {"email": email_norm})
        if not (password or "").strip():
            return err("Password is required.", None)
        if not (name or "").strip():
            return err("Name is required.", None)

        u = DemoUser(
            id=STORES.new_id(),
            name=name.strip(),
            email=email_norm,
            password=password,
            created_at_ms=STORES.now_ms(),
        )
        STORES.users.append(u)
        logger.info("demo_create_user user_id=%s email=%s", u.id, u.email)
        return _ok({"user": STORES.dump_user(u)}, "User created.")

    @mcp.tool()
    async def demo_login_user(email: str, password: str) -> dict[str, Any]:
        """
        Demo: login and receive a demo session token.
        """
        email_norm = (email or "").strip().lower()
        u = STORES.user_by_email(email_norm)
        if not u or u.password != password:
            return err("Invalid email or password.", {"email": email_norm})
        token = STORES.new_token()
        STORES.sessions[token] = u.id
        logger.info("demo_login_user user_id=%s", u.id)
        return _ok({"token": token, "user": STORES.dump_user(u)}, "Login successful.")

    # -----------------
    # Employees (demo)
    # -----------------

    @mcp.tool()
    async def demo_add_employee(
        name: str,
        title: str | None = None,
        email: str | None = None,
        department: str | None = None,
        *,
        token: str | None = None,
    ) -> dict[str, Any]:
        user_id = _require_token(token)
        if not user_id:
            return err("Unauthorized: missing or invalid token.", None)
        if not (name or "").strip():
            return err("Employee name is required.", None)

        now = STORES.now_ms()
        emp = DemoEmployee(
            id=STORES.new_id(),
            name=name.strip(),
            title=title.strip() if isinstance(title, str) and title.strip() else None,
            email=email.strip().lower() if isinstance(email, str) and email.strip() else None,
            department=department.strip() if isinstance(department, str) and department.strip() else None,
            created_by_user_id=user_id,
            created_at_ms=now,
            updated_at_ms=now,
        )
        STORES.employees.append(emp)
        logger.info("demo_add_employee employee_id=%s by_user=%s", emp.id, user_id)
        return _ok({"employee": STORES.dump_employee(emp)}, "Employee added.")

    @mcp.tool()
    async def demo_list_employees(*, token: str | None = None) -> dict[str, Any]:
        user_id = _require_token(token)
        if not user_id:
            return err("Unauthorized: missing or invalid token.", None)
        logger.info("demo_list_employees by_user=%s", user_id)
        return _ok({"employees": [STORES.dump_employee(e) for e in STORES.employees]}, "Employees listed.")

    @mcp.tool()
    async def demo_update_employee(
        employee_id: str,
        *,
        name: str | None = None,
        title: str | None = None,
        email: str | None = None,
        department: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        user_id = _require_token(token)
        if not user_id:
            return err("Unauthorized: missing or invalid token.", None)
        emp = STORES.employee_by_id(employee_id)
        if not emp:
            return err("Employee not found.", {"employee_id": employee_id})

        changed: dict[str, Any] = {}
        if name is not None:
            v = name.strip()
            if not v:
                return err("Employee name cannot be empty.", None)
            emp.name = v
            changed["name"] = v
        if title is not None:
            v = title.strip()
            emp.title = v if v else None
            changed["title"] = emp.title
        if email is not None:
            v = email.strip().lower()
            emp.email = v if v else None
            changed["email"] = emp.email
        if department is not None:
            v = department.strip()
            emp.department = v if v else None
            changed["department"] = emp.department

        emp.updated_at_ms = STORES.now_ms()
        logger.info("demo_update_employee employee_id=%s by_user=%s changed=%s", emp.id, user_id, sorted(changed.keys()))
        return _ok({"employee": STORES.dump_employee(emp), "changed": changed}, "Employee updated.")

    @mcp.tool()
    async def demo_delete_employee(employee_id: str, *, token: str | None = None) -> dict[str, Any]:
        user_id = _require_token(token)
        if not user_id:
            return err("Unauthorized: missing or invalid token.", None)
        emp = STORES.employee_by_id(employee_id)
        if not emp:
            return err("Employee not found.", {"employee_id": employee_id})

        # Unassign tasks before deleting employee.
        unassigned_task_ids: list[str] = []
        for t in STORES.tasks:
            if t.assigned_to_employee_id == emp.id:
                t.assigned_to_employee_id = None
                t.updated_at_ms = STORES.now_ms()
                unassigned_task_ids.append(t.id)

        STORES.employees = [e for e in STORES.employees if e.id != emp.id]
        logger.info(
            "demo_delete_employee employee_id=%s by_user=%s unassigned_tasks=%d",
            emp.id,
            user_id,
            len(unassigned_task_ids),
        )
        return _ok(
            {"deleted_employee_id": emp.id, "unassigned_task_ids": unassigned_task_ids},
            "Employee deleted.",
        )

    # --------------
    # Tasks (demo)
    # --------------

    @mcp.tool()
    async def demo_assign_task(
        title: str,
        *,
        description: str | None = None,
        employee_id: str | None = None,
        due_date: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        user_id = _require_token(token)
        if not user_id:
            return err("Unauthorized: missing or invalid token.", None)
        if not (title or "").strip():
            return err("Task title is required.", None)
        if employee_id is not None and employee_id.strip():
            if not STORES.employee_by_id(employee_id):
                return err("Employee not found for assignment.", {"employee_id": employee_id})

        now = STORES.now_ms()
        t = DemoTask(
            id=STORES.new_id(),
            title=title.strip(),
            description=description.strip() if isinstance(description, str) and description.strip() else None,
            status="todo",
            assigned_to_employee_id=employee_id.strip() if isinstance(employee_id, str) and employee_id.strip() else None,
            created_by_user_id=user_id,
            due_date=due_date.strip() if isinstance(due_date, str) and due_date.strip() else None,
            created_at_ms=now,
            updated_at_ms=now,
        )
        STORES.tasks.append(t)
        logger.info("demo_assign_task task_id=%s assigned_to=%s by_user=%s", t.id, t.assigned_to_employee_id, user_id)
        return _ok({"task": STORES.dump_task(t)}, "Task created.")

    @mcp.tool()
    async def demo_list_tasks(
        *,
        status: TaskStatus | None = None,
        employee_id: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        user_id = _require_token(token)
        if not user_id:
            return err("Unauthorized: missing or invalid token.", None)

        tasks = STORES.tasks
        if status is not None:
            tasks = [t for t in tasks if t.status == status]
        if employee_id is not None and employee_id.strip():
            tasks = [t for t in tasks if t.assigned_to_employee_id == employee_id.strip()]

        logger.info(
            "demo_list_tasks by_user=%s status=%s employee_id=%s count=%d",
            user_id,
            status,
            employee_id,
            len(tasks),
        )
        return _ok({"tasks": [STORES.dump_task(t) for t in tasks]}, "Tasks listed.")

    @mcp.tool()
    async def demo_update_task(
        task_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
        status: TaskStatus | None = None,
        employee_id: str | None = None,
        due_date: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        user_id = _require_token(token)
        if not user_id:
            return err("Unauthorized: missing or invalid token.", None)
        t = STORES.task_by_id(task_id)
        if not t:
            return err("Task not found.", {"task_id": task_id})

        changed: dict[str, Any] = {}
        if title is not None:
            v = title.strip()
            if not v:
                return err("Task title cannot be empty.", None)
            t.title = v
            changed["title"] = v
        if description is not None:
            v = description.strip()
            t.description = v if v else None
            changed["description"] = t.description
        if status is not None:
            t.status = status
            changed["status"] = status
        if employee_id is not None:
            v = employee_id.strip()
            if v:
                if not STORES.employee_by_id(v):
                    return err("Employee not found for assignment.", {"employee_id": v})
                t.assigned_to_employee_id = v
            else:
                t.assigned_to_employee_id = None
            changed["assigned_to_employee_id"] = t.assigned_to_employee_id
        if due_date is not None:
            v = due_date.strip()
            t.due_date = v if v else None
            changed["due_date"] = t.due_date

        t.updated_at_ms = STORES.now_ms()
        logger.info("demo_update_task task_id=%s by_user=%s changed=%s", t.id, user_id, sorted(changed.keys()))
        return _ok({"task": STORES.dump_task(t), "changed": changed}, "Task updated.")

    @mcp.tool()
    async def demo_delete_task(task_id: str, *, token: str | None = None) -> dict[str, Any]:
        user_id = _require_token(token)
        if not user_id:
            return err("Unauthorized: missing or invalid token.", None)
        t = STORES.task_by_id(task_id)
        if not t:
            return err("Task not found.", {"task_id": task_id})
        STORES.tasks = [x for x in STORES.tasks if x.id != t.id]
        logger.info("demo_delete_task task_id=%s by_user=%s", t.id, user_id)
        return _ok({"deleted_task_id": t.id}, "Task deleted.")

