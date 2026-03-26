from __future__ import annotations

import secrets
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal


TaskStatus = Literal["todo", "in_progress", "done", "blocked"]


@dataclass
class DemoUser:
    id: str
    name: str
    email: str
    password: str
    created_at_ms: int


@dataclass
class DemoEmployee:
    id: str
    name: str
    title: str | None
    email: str | None
    department: str | None
    created_by_user_id: str | None
    created_at_ms: int
    updated_at_ms: int


@dataclass
class DemoTask:
    id: str
    title: str
    description: str | None
    status: TaskStatus
    assigned_to_employee_id: str | None
    created_by_user_id: str | None
    due_date: str | None
    created_at_ms: int
    updated_at_ms: int


@dataclass
class DemoStores:
    users: list[DemoUser] = field(default_factory=list)
    employees: list[DemoEmployee] = field(default_factory=list)
    tasks: list[DemoTask] = field(default_factory=list)
    # token -> user_id
    sessions: dict[str, str] = field(default_factory=dict)

    def now_ms(self) -> int:
        return int(time.time() * 1000)

    def new_id(self) -> str:
        return str(uuid.uuid4())

    def new_token(self) -> str:
        # short-but-safe; only used for in-memory demo sessions
        return secrets.token_urlsafe(24)

    def user_by_email(self, email: str) -> DemoUser | None:
        e = email.strip().lower()
        for u in self.users:
            if u.email.lower() == e:
                return u
        return None

    def user_by_id(self, user_id: str) -> DemoUser | None:
        for u in self.users:
            if u.id == user_id:
                return u
        return None

    def employee_by_id(self, employee_id: str) -> DemoEmployee | None:
        for emp in self.employees:
            if emp.id == employee_id:
                return emp
        return None

    def task_by_id(self, task_id: str) -> DemoTask | None:
        for t in self.tasks:
            if t.id == task_id:
                return t
        return None

    def require_session(self, token: str | None) -> str | None:
        if not token:
            return None
        return self.sessions.get(token)

    def dump_user(self, u: DemoUser) -> dict[str, Any]:
        return {
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "created_at_ms": u.created_at_ms,
        }

    def dump_employee(self, e: DemoEmployee) -> dict[str, Any]:
        return {
            "id": e.id,
            "name": e.name,
            "title": e.title,
            "email": e.email,
            "department": e.department,
            "created_by_user_id": e.created_by_user_id,
            "created_at_ms": e.created_at_ms,
            "updated_at_ms": e.updated_at_ms,
        }

    def dump_task(self, t: DemoTask) -> dict[str, Any]:
        return {
            "id": t.id,
            "title": t.title,
            "description": t.description,
            "status": t.status,
            "assigned_to_employee_id": t.assigned_to_employee_id,
            "created_by_user_id": t.created_by_user_id,
            "due_date": t.due_date,
            "created_at_ms": t.created_at_ms,
            "updated_at_ms": t.updated_at_ms,
        }


STORES = DemoStores()


def seed_demo_data() -> None:
    """
    Seed sample data once per process.
    Safe to call multiple times.
    """
    if STORES.users or STORES.employees or STORES.tasks:
        return

    now = STORES.now_ms()

    admin = DemoUser(
        id=STORES.new_id(),
        name="Demo Admin",
        email="admin@demo.local",
        password="admin123",
        created_at_ms=now,
    )
    staff = DemoUser(
        id=STORES.new_id(),
        name="Demo Manager",
        email="manager@demo.local",
        password="manager123",
        created_at_ms=now,
    )
    STORES.users.extend([admin, staff])

    e1 = DemoEmployee(
        id=STORES.new_id(),
        name="Ava Patel",
        title="HR Specialist",
        email="ava.patel@demo.local",
        department="HR",
        created_by_user_id=admin.id,
        created_at_ms=now,
        updated_at_ms=now,
    )
    e2 = DemoEmployee(
        id=STORES.new_id(),
        name="Noah Kim",
        title="Office Coordinator",
        email="noah.kim@demo.local",
        department="Operations",
        created_by_user_id=admin.id,
        created_at_ms=now,
        updated_at_ms=now,
    )
    STORES.employees.extend([e1, e2])

    t1 = DemoTask(
        id=STORES.new_id(),
        title="Prepare onboarding packet",
        description="Compile HR docs and welcome email template.",
        status="in_progress",
        assigned_to_employee_id=e1.id,
        created_by_user_id=staff.id,
        due_date=None,
        created_at_ms=now,
        updated_at_ms=now,
    )
    t2 = DemoTask(
        id=STORES.new_id(),
        title="Restock pantry supplies",
        description="Order coffee, tea, and snacks for next week.",
        status="todo",
        assigned_to_employee_id=e2.id,
        created_by_user_id=staff.id,
        due_date=None,
        created_at_ms=now,
        updated_at_ms=now,
    )
    STORES.tasks.extend([t1, t2])

