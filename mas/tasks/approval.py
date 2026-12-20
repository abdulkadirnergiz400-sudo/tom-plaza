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
    def __init__(self, operators, *, retry_input=False):
        self._retry_input = retry_input
        # Trusted configuration: (project, version, kind) -> set of OS identities.
        self._policy = {key: frozenset(users) for key, users in operators.items()}

    def _prompt(self, scope, task):
        identity = principal()
        if identity not in self._policy.get((*scope, task.kind), ()):
            raise PermissionError("Operator not allowed")
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise PermissionError("Interactive terminal required")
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
        heading = f"{ascii(scope)} {task.kind} {task.id} attempt={attempt}"
        tries = 3 if self._retry_input else 1
        used = set()
        for n in range(tries):
            nonce = secrets.token_hex(4)
            if nonce in used or principal() != identity:
                raise PermissionError("Invalid approval session")
            used.add(nonce)
            answer = input(f"{heading}\nType APPROVE {nonce} or REJECT {nonce}: ")
            if answer in (f"APPROVE {nonce}", f"REJECT {nonce}"):
                if principal() != identity:
                    raise PermissionError("Operator changed")
                break
            if answer.strip() != answer or "  " in answer:
                display_notice("Fazladan boşluk var. Karar kaydedilmedi.")
            elif answer.startswith(("APPROVE ", "REJECT ")):
                display_notice("Kod eşleşmedi. Karar kaydedilmedi.")
            else:
                display_notice("Komut geçersiz. Karar kaydedilmedi.")
            if n + 1 < tries:
                display_notice("Yeni kodla tekrar deneyin. APPROVE veya REJECT, tek boşluk ve gösterilen kod.")
        else:
            raise PermissionError("No explicit decision")
        return _Decision(scope, task.id, attempt, hashlib.sha256(identity.encode()).hexdigest(),
                         "approved" if answer.startswith("APPROVE ") else "rejected")


def finish_terminal(status):
    """Keep the outcome visible in a GUI-launched console, outside executor locks."""
    from .models import TaskStatus as S
    display_notice({
        S.SUCCEEDED: "Teslim tamamlandı. Rapor ve manifest doğrulandı.",
        S.CANCELLED: "İşlem iptal edildi. Pano kayıtlarını kontrol edin.",
        S.AWAITING_APPROVAL: "Geçerli karar alınmadı. İlgili onay bekliyor. Panoyu yenileyin.",
        S.BLOCKED: "Akış engellendi. Ayrıntılar için panoyu yenileyin.",
    }.get(status, "İşlem durdu. Kayıtları kontrol edin. Otomatik tekrar yok."))
    if sys.stdin.isatty() and sys.stdout.isatty():
        try:
            input("Panoyu yenileyin. Kapatmak için Enter: ")
        except (EOFError, OSError, KeyboardInterrupt):
            pass
    raise SystemExit(0 if status == S.SUCCEEDED else 1)
