from dataclasses import dataclass, field
from enum import Enum


class TaskStatus(str, Enum):
    PENDING = "pending"
    BLOCKED = "blocked"
    AWAITING_APPROVAL = "awaiting_approval"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


@dataclass(frozen=True)
class Task:
    kind: str
    inputs: tuple[str, ...] = ()
    params: dict = field(default_factory=dict)
    requires_approval: bool = False
    max_retries: int = 2


@dataclass(frozen=True)
class TaskRecord(Task):
    id: str = ""
    dependencies: tuple[str, ...] = ()
    status: TaskStatus = TaskStatus.PENDING
    retries: int = 0
    output_id: str | None = None
    reused: bool = False
