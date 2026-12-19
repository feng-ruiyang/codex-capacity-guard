"""Quota Steer. A local, one-shot, per-chat advisory hook for Codex."""
import base64
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import struct
import sys
import tempfile
import time
import unicodedata

NOTICE = "模型额度达到下限，请尽快结束工作"
WINDOWS = {"周": (10080,), "5h": (300,), "任一": (300, 10080)}
LABEL = {10080: "周", 300: "5 小时"}
MAX_AGE = 900
MAX_TAIL = 8 << 20
VALID_ID = re.compile(r"[a-zA-Z0-9_-]{1,128}")
USAGE = "请单独发送「额度下限 40」，数字为 1–99 的整数，末尾可选 周、5h 或 任一。"
EVENTS = ("UserPromptSubmit", "PreToolUse", "PostToolUse")


def control(prompt):
    line = unicodedata.normalize("NFKC", prompt).strip().lower()
    if line in ("额度状态", "额度下限 状态", "quota-steer status"):
        return ("status",)
    if line in ("关闭额度提醒", "额度下限 关闭", "quota-steer off"):
        return ("off",)
    m = re.fullmatch(r"(?:额度下限|quota-steer)[ \t]*([0-9]+)%?(?:[ \t]+(周|5h|任一|weekly|any|5小时))?", line)
    if m:
        if not re.fullmatch(r"[1-9][0-9]?", m[1]):
            return ("invalid",)
        mode = {"weekly": "周", "any": "任一", "5小时": "5h"}.get(m[2], m[2] or "周")
        return ("set", int(m[1]), mode)
    return None


def records(path):
    """Visit only complete records, newest first, without loading the whole chat."""
    with path.open("rb") as f:
        end = f.seek(0, 2)
        floor = max(end - MAX_TAIL, 0)
        carry = b""
        while end > floor:
            start = max(floor, end - 65536)
            f.seek(start)
            lines = (f.read(end - start) + carry).split(b"\n")
            carry = lines.pop(0)
            # Tool outputs can be megabytes. A quota record is normally < 2 KiB.
            if len(carry) > 256 * 1024:
                carry = b""
            if start == 0:
                lines.insert(0, carry)
            for raw in reversed(lines):
                if b'"token_count"' not in raw or b'"rate_limits"' not in raw:
                    continue
                try:
                    row = json.loads(raw)
                except (ValueError, RecursionError):
                    continue
                if isinstance(row, dict) and row.get("type") == "event_msg":
                    payload = row.get("payload")
                    if isinstance(payload, dict) and payload.get("type") == "token_count":
                        yield row.get("timestamp"), payload.get("rate_limits")
            end = start


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def observe(transcript, sid, mode, now):
    if not transcript:
        return None
    path = Path(transcript)
    if not path.is_absolute() or not path.name.endswith("-" + sid + ".jsonl") or not path.is_file():
        return None
    try:
        for stamp, limits in records(path):
            if not isinstance(limits, dict) or limits.get("limit_id") != "codex":
                continue
            t = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if t.tzinfo is None or not -5 <= now - t.timestamp() <= MAX_AGE:
                return None
            available = []
            for key in ("primary", "secondary"):
                w = limits.get(key)
                if not isinstance(w, dict):
                    continue
                mins, used, reset = w.get("window_minutes"), w.get("used_percent"), w.get("resets_at")
                if (mins in WINDOWS[mode] and number(used) and 0 <= used <= 100
                        and number(reset) and reset > now):
                    available.append((100 - used, mins))
            # Never substitute an older reading when the newest snapshot is invalid.
            return min(available, default=None)
    except (OSError, ValueError, AttributeError, OverflowError, TypeError):
        pass
    return None


def atomic_save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as f:
        temp = Path(f.name)
        try:
            json.dump(data, f)
            f.flush()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def validate_message(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 2000:
        raise ValueError("Steer 文案不能为空，最多 2000 个字符。")
    if any(unicodedata.category(ch) in ("Cc", "Cs") and ch not in "\n\t" for ch in value):
        raise ValueError("Steer 文案含有不可用的控制字符。")
    if control(value):
        raise ValueError("请使用自然语言，避免把额度控制命令当作 Steer 文案。")
    return value


def message_path(data, sid):
    return data / (f"{sid}.message.json" if sid else ".default-message.json")


def save_message(data, sid, text):
    target = message_path(data, sid)
    if text is None:
        target.unlink(missing_ok=True)
    else:
        atomic_save(target, {"text": validate_message(text)})


def resolve_message(data, sid):
    scopes = [(sid, "会话"), (None, "全局")] if sid else [(None, "全局")]
    for scope, label in scopes:
        try:
            configured = json.loads(message_path(data, scope).read_text())
            return validate_message(configured["text"]), label
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return NOTICE, "内置"


@contextlib.contextmanager
def locked(data, sid):
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (data / ((sid or ".default") + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def describe(reading):
    if reading is None:
        return "尚无有效读数，等待本对话更新额度"
    remaining, mins = reading
    return f"{LABEL[mins]}额度剩余 {remaining:g}%"


def reply(message):
    # Intercept exclusively the user's standalone control line. Never block tools.
    return {"decision": "block", "reason": "额度收尾 · " + message}


class LocalServer:
    """Minimal RFC 6455 client for the Codex Unix socket. No TCP or credentials."""
    def __init__(self, path, timeout=1.5):
        self.deadline = time.monotonic() + timeout
        self.sock = socket.socket(socket.AF_UNIX)
        try:
            self.sock.settimeout(timeout)
            self.sock.connect(str(path))
            key = base64.b64encode(os.urandom(16))
            self.sock.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\n"
                              b"Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                              b"Sec-WebSocket-Key: " + key + b"\r\n\r\n")
            headers = bytearray()
            while not headers.endswith(b"\r\n\r\n") and len(headers) < 8192:
                headers += self.read(1)
            accept = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
            if not headers.startswith(b"HTTP/1.1 101 ") or accept not in headers.split():
                raise ValueError("upgrade failed")
        except Exception:
            self.close()
            raise

    def close(self):
        self.sock.close()

    def read(self, size):
        data = bytearray()
        while len(data) < size:
            left = self.deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError()
            self.sock.settimeout(left)
            chunk = self.sock.recv(size - len(data))
            if not chunk:
                raise EOFError()
            data += chunk
        return bytes(data)

    def frame(self, payload, opcode=1):
        n = len(payload)
        length = bytes([128 | n]) if n < 126 else b"\xfe" + struct.pack("!H", n)
        mask = os.urandom(4)
        masked = bytes(v ^ mask[i % 4] for i, v in enumerate(payload))
        self.sock.sendall(bytes([128 | opcode]) + length + mask + masked)

    def send(self, message):
        self.frame(json.dumps(message).encode())

    def receive(self):
        data = bytearray()
        while True:
            first, size = self.read(2)
            opcode = first & 15
            if size >= 128 or first & 112 or opcode not in (0, 1, 9, 10):
                raise ValueError("unexpected server frame")
            if size in (126, 127):
                size = int.from_bytes(self.read(2 if size == 126 else 8), "big")
            if size + len(data) > 1024 * 1024:
                raise ValueError("frame too large")
            chunk = self.read(size)
            if opcode == 9:
                self.frame(chunk, 10)
            elif opcode != 10:
                data += chunk
                if first & 128:
                    return json.loads(data)

    def request(self, rid, method, params):
        self.send(dict(id=rid, method=method, params=params))
        while True:
            msg = self.receive()
            if msg.get("id") == rid and "method" not in msg:
                return msg.get("result")


def send_native(home, sid, turn, message=NOTICE):
    """Only steer a matching active turn; never resume, enqueue, start or interrupt."""
    if not isinstance(turn, str) or not VALID_ID.fullmatch(turn):
        return False
    path = home / "app-server-control" / "app-server-control.sock"
    try:
        if not path.is_socket() or path.stat().st_uid != os.getuid():
            return False
        with contextlib.closing(LocalServer(path)) as server:
            if not server.request(1, "initialize", {
                    "clientInfo": {"name": "quota_steer", "version": "1.2.0"}}):
                return False
            server.send({"method": "initialized"})
            result = server.request(2, "turn/steer", {
                "threadId": sid, "expectedTurnId": turn,
                "input": [{"type": "text", "text": message}]})
            return isinstance(result, dict) and result.get("turnId") == turn
    except (OSError, EOFError, ValueError, AttributeError, RecursionError):
        return False


def handle(event, data, home, native=send_native, *, custom_message=None):
    name = event.get("hook_event_name")
    sid = event.get("session_id")
    if name not in EVENTS or event.get("agent_id") or not sid or not VALID_ID.fullmatch(sid):
        return {}
    cmd = control(event.get("prompt", "")) if name == "UserPromptSubmit" else None
    path = data / (sid + ".json")
    if cmd == ("invalid",):
        return reply(USAGE)
    if not cmd and not path.exists():
        return {}
    with locked(data, sid):
        if cmd == ("off",):
            path.unlink(missing_ok=True)
            save_message(data, sid, None)
            return reply("本对话已关闭额度提醒。")
        if cmd and cmd[0] == "set":
            if custom_message is not None:
                save_message(data, sid, custom_message)
            state = {"threshold": cmd[1], "mode": cmd[2]}
            atomic_save(path, state)
        elif path.exists():
            try:
                state = json.loads(path.read_text())
            except ValueError:
                state = None
            if not (isinstance(state, dict) and type(state.get("threshold")) is int
                    and 1 <= state["threshold"] <= 99 and state.get("mode") in WINDOWS):
                return reply("设置损坏，请重新设置。") if cmd else {}
        else:
            if cmd:
                reading = observe(event.get("transcript_path"), sid, "周", time.time())
                return reply(f"本对话未开启。{describe(reading)}。{USAGE}")
            return {}
        threshold, mode = state["threshold"], state["mode"]
        limit = f"{mode} · 下限 {threshold}%"
        if state.get("sent") == "pending":
            return reply(f"{limit} · 上次发送结果未确认。请重新设置。") if cmd else {}
        if state.get("sent"):
            return reply(f"{limit} · 已提醒一次（{state['sent']}），重新设置即可再次开启。") if cmd else {}
        reading = observe(event.get("transcript_path"), sid, mode, time.time())
        low = reading is not None and reading[0] <= threshold
        if cmd:
            hint = "已到下限，下次普通请求将提醒。" if low else "达到下限时提醒一次。"
            return reply(f"本对话已开启 · {limit} · {describe(reading)}。{hint}")
        if not low:
            return {}
        # Persist a claim before making a side-effecting RPC, under the per-chat lock.
        message, _ = resolve_message(data, sid)
        native_ok = False
        if name != "UserPromptSubmit":
            atomic_save(path, {**state, "sent": "pending"})
            native_ok = native(home, sid, event.get("turn_id"), message)
        channel = "原生 Steer" if native_ok else "Hook"
        atomic_save(path, {**state, "sent": channel})
        output = {"systemMessage": f"额度收尾 · {describe(reading)}，下限 {threshold}% · {channel} · {message}"}
        if not native_ok:
            output["hookSpecificOutput"] = {"hookEventName": name, "additionalContext": message}
        return output


def main():
    event = {}
    try:
        event = json.load(sys.stdin)
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        data = Path(os.environ.get("PLUGIN_DATA") or home / "quota-steer")
        if not data.is_absolute() or not home.is_absolute():
            raise ValueError("relative settings path")
        return handle(event, data, home)
    except Exception:
        # No transcript, command text or exception details in UI/logs.
        if isinstance(event, dict) and event.get("hook_event_name") == "UserPromptSubmit":
            if isinstance(event.get("prompt"), str) and control(event["prompt"]):
                return reply("未能读写插件状态。请检查插件目录权限并重新设置。")
        return {}


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False))
