"""Local-only review hints. No raw documents or model prose cross the boundary."""
import http.client
import json
import re
import socket
import threading
import time
from pathlib import Path

from .review_source import pack, sha

VERSION = "review-hint-v1"
PORT = 11434
TIMEOUT = 30
LIMIT = 16384
_LOCK = threading.Lock()
_HINTS = {
    "risk": ("forge", "Forge tarafından işaretlenen dosyaları elle inceleyin."),
    "rights": ("license", "Lisans kapsamını hak sahibinden doğrulayın."),
    "hardware": ("hardware", "Hedef donanımda bellek ölçümü isteyin."),
    "scope": ("inventory", "Taranan dosyaların inceleme kapsamını kontrol edin."),
}
_SYSTEM = "Choose one allowed review priority. Return only JSON with check and source."


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def _decode(raw):
    if len(raw) > LIMIT:
        raise ValueError("Response too large")
    result = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if type(result) is not dict:
        raise ValueError("Expected object")
    return result


def allowed(model):
    names = json.loads(Path(__file__).with_name("ollama_models.json").read_text(encoding="utf-8"))
    if (type(names) is not list or type(model) is not str or len(model) > 64
            or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*:[a-z0-9][a-z0-9.-]*", model)
            or "cloud" in model or model not in names):
        raise ValueError("Model is not locally allowlisted")
    return model


def _http(host, path, payload, deadline):
    if host not in ("127.0.0.1", "::1") or (path, payload is None) not in (
            ("/api/tags", True), ("/api/chat", False)):
        raise PermissionError("Local endpoint required")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    conn = http.client.HTTPConnection(host, PORT, timeout=remaining)
    timer = None
    try:
        conn.connect()
        sock = conn.sock
        if sock.getpeername()[:2] != (host, PORT):
            raise PermissionError("Unexpected peer")

        def expire():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                return

        timer = threading.Timer(max(0, deadline - time.monotonic()), expire)
        timer.daemon = True
        timer.start()
        conn.request("GET" if payload is None else "POST", path, body=payload,
                     headers={"Content-Type": "application/json", "Accept-Encoding": "identity"})
        response = conn.getresponse()
        if (response.status != 200 or response.getheader("Content-Encoding", "identity") != "identity"
                or int(response.getheader("Content-Length", "0")) > LIMIT):
            raise ValueError("Invalid local response")
        raw = response.read(LIMIT + 1)
        if time.monotonic() >= deadline:
            raise TimeoutError
        return _decode(raw)
    finally:
        if timer:
            timer.cancel()
        conn.close()


def choices(scan, docs):
    # Project fresh enums only. Never include values, paths, hashes or free text.
    codes = ["scope"]
    if scan.get("p0") or scan.get("manual"):
        codes.append("risk")
    if docs["license"] != "sample_mit":
        codes.append("rights")
    if not docs["hardware"]:
        codes.append("hardware")
    return [{"check": code, "source": _HINTS[code][0]} for code in codes]


def _validate(response, model, options):
    fields = {"model", "message", "done", "done_reason", "created_at", "total_duration",
              "load_duration", "prompt_eval_count", "prompt_eval_duration", "eval_count",
              "eval_duration"}
    if (not set(response) <= fields or response.get("model") != model
            or response.get("done") is not True or response.get("done_reason", "stop") != "stop"):
        raise ValueError("Incomplete or unexpected generation")
    message = response["message"]
    if (type(message) is not dict or set(message) != {"role", "content"}
            or message["role"] != "assistant" or type(message["content"]) is not str):
        raise ValueError("Unexpected message")
    raw = message["content"].encode()
    if len(raw) > 256:
        raise ValueError("Oversized selection")
    selected = _decode(raw)
    if selected not in options:
        raise ValueError("Unknown selection or citation")
    return selected


def suggest(model, scan, docs):
    """Called only by the approved handler. Return a receipt, never raw model text."""
    allowed(model)
    options = choices(scan, docs)
    payload = pack({
        "model": model, "stream": False, "keep_alive": 0,
        "messages": [{"role": "system", "content": _SYSTEM},
                     {"role": "user", "content": pack(options).decode()}],
        "options": {"num_ctx": 1024, "num_predict": 64, "temperature": 0},
        "format": {"type": "object", "additionalProperties": False,
                   "required": ["check", "source"],
                   "properties": {key: {"type": "string", "enum": [o[key] for o in options]}
                                  for key in ("check", "source")}},
    })
    receipt = {"mode": "fallback", "model": model, "digest": None, "template": VERSION,
               "input_sha256": sha(payload), "output_sha256": None, "selection": None}
    if not _LOCK.acquire(blocking=False):
        return receipt
    try:
        deadline = time.monotonic() + TIMEOUT
        tags = _http("127.0.0.1", "/api/tags", None, deadline)
        matches = [m for m in tags["models"] if m.get("name") == model]
        if len(matches) != 1:
            return receipt
        tag = matches[0]
        if ("remote_host" in tag or "remote_model" in tag or tag.get("model", model) != model
                or not re.fullmatch("[0-9a-f]{64}", tag["digest"])):
            return receipt
        receipt["digest"] = tag["digest"]
        result = _http("127.0.0.1", "/api/chat", payload, deadline)
        selected = _validate(result, model, options)
        receipt.update(mode="local_suggestion", selection=selected,
                       output_sha256=sha(pack(selected)))
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError,
            AttributeError, RecursionError, OverflowError):
        pass
    finally:
        _LOCK.release()
    return receipt


def appendix(receipt, scan, docs):
    if receipt["mode"] == "fallback" and receipt["selection"] is None:
        return b""
    selected = receipt["selection"]
    if (receipt["mode"] != "local_suggestion" or selected not in choices(scan, docs)
            or sha(pack(selected)) != receipt["output_sha256"]):
        raise ValueError("Unbound suggestion")
    text = _HINTS[selected["check"]][1]
    return ("\n## Yerel model önerisi — insan incelemesi gerekli\n\n"
            f"{text} [{selected['source']}]\n\n"
            "Önceliği model seçti. Bu öneri doğrulanmış bulgu veya yayın izni değildir.\n").encode()
