"""Interactive authorization. Configuration and terminal belong to the operator."""
import hashlib
import os
import secrets
import sys
from dataclasses import dataclass


def display_notice(text):
    """Keep the review prompt readable on legacy Windows console encodings."""
    try:
        print(text)
    except UnicodeEncodeError:
        latin = text.translate(str.maketrans("ıİğĞşŞçÇöÖüÜ—", "iIgGsScCoOuU-"))
        print(latin.encode("ascii", "backslashreplace").decode("ascii"))


def principal():
    if os.name != "nt":
        return f"uid:{os.geteuid()}"
    import ctypes
    name = ctypes.create_unicode_buffer(1024)
    size = ctypes.c_ulong(len(name))
    if not ctypes.windll.secur32.GetUserNameExW(2, name, ctypes.byref(size)):
        raise PermissionError("Windows identity unavailable")
    return name.value.casefold()


@dataclass(frozen=True)
class _Decision:
    scope: tuple
    task_id: str
    attempt: int
    operator_hash: str
    action: str


class ApprovalGate:
    def __init__(self, operators):
        # Trusted configuration: (project, version, kind) -> set of OS identities.
        self._policy = {key: frozenset(users) for key, users in operators.items()}

    def _prompt(self, scope, task):
        identity = principal()
        if identity not in self._policy.get((*scope, task.kind), ()):
            raise PermissionError("Operator not allowed")
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise PermissionError("Interactive terminal required")
        nonce = secrets.token_hex(4)
        attempt = task.retries + 1
        if scope[0].startswith("scout-ui-"):
            display_notice({"scout.resolve": "Scout · Meta bilgileri izni",
                            "scout.fetch": "Scout · Commit içeriği izni",
                            "deliver": "Teslim izni"}[task.kind])
        if task.kind == "ollama.suggest":
            from .ollama import allowed
            print("Yerel Ollama 127.0.0.1:11434 |", allowed(task.params["model"]))
            display_notice("Yalnız sabit inceleme seçenekleri gönderilir. Model önerisini teslimden önce inceleyin.")
        if task.kind in ("scout.resolve", "scout.fetch") and "intent" in task.params:
            from .github_source import intent
            if task.params != intent(task.kind, task.params["url"], task.params["commit"],
                                     task.params["request"]):
                raise PermissionError("Network scope mismatch")
            print("Anonymous GitHub GET:", task.params["url"], task.params["commit"])
            print("Network intent SHA-256:", task.params["intent"])
        answer = input(f"{ascii(scope)} {task.kind} {task.id} attempt={attempt}\n"
                       f"Type APPROVE {nonce} or REJECT {nonce}: ")
        if answer not in (f"APPROVE {nonce}", f"REJECT {nonce}"):
            raise PermissionError("No explicit decision")
        return _Decision(scope, task.id, attempt, hashlib.sha256(identity.encode()).hexdigest(),
                         "approved" if answer.startswith("APPROVE ") else "rejected")
