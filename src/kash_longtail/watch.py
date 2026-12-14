"""Pure-stdlib real-time SSE and RFC 6455 TLS WebSocket streamer for Kash Longtail Stack.

Supports:
  - SSE streams via urllib.request (local beacon http://127.0.0.1:4030/v1/stream or
    edge https://staccgoldmine.fun/api/stream).
  - Minimal pure-stdlib RFC 6455 TLS WebSocket client connecting to Solana mainnet
    wss://api.mainnet-beta.solana.com (with publicnode fallback), subscribing to:
      * slotSubscribe
      * logsSubscribe on live monolith 62c8kgj1MYxCsXqVkxBuTcdKZaBu5rwvkrH1uRpLAiHm
      * accountSubscribe on locked boundary LP pools (8Pnv6wtW, GMHYkP8i, HMbiYcA9)
  - Auto mode: local beacon SSE first, then seamless fallback to Solana wss://.

Strictly read-only: zero private keys, zero signing, zero external pip dependencies.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import ssl
import struct
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple
from urllib import parse as urllib_parse
from urllib import request as urllib_request

from .registry import LOCKED_BOUNDARY_LP_POOLS
from .txv1 import KASH_PROTOCOL_DEFAULT_PROGRAM_ID

DEFAULT_LOCAL_SSE_URL = "http://127.0.0.1:4030/v1/stream"
DEFAULT_REMOTE_SSE_URL = "https://staccgoldmine.fun/api/stream"
DEFAULT_SOLANA_WSS_URL = "wss://api.mainnet-beta.solana.com"
FALLBACK_SOLANA_WSS_URL = "wss://solana-rpc.publicnode.com"

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
WS_OP_CONTINUATION = 0x0
WS_OP_TEXT = 0x1
WS_OP_BINARY = 0x2
WS_OP_CLOSE = 0x8
WS_OP_PING = 0x9
WS_OP_PONG = 0xA


def compute_ws_accept_key(sec_websocket_key: str) -> str:
    """Compute RFC 6455 Sec-WebSocket-Accept digest from Sec-WebSocket-Key."""
    digest = hashlib.sha1((sec_websocket_key.strip() + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def encode_ws_frame(
    payload: bytes,
    *,
    opcode: int = WS_OP_TEXT,
    fin: bool = True,
    masked: bool = True,
    mask_key: Optional[bytes] = None,
) -> bytes:
    """Encode a single RFC 6455 WebSocket frame (client frames are masked by default)."""
    first = (0x80 if fin else 0x00) | (opcode & 0x0F)
    length = len(payload)
    mask_bit = 0x80 if masked else 0x00
    header = bytearray([first])
    if length < 126:
        header.append(mask_bit | length)
    elif length <= 0xFFFF:
        header.append(mask_bit | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(mask_bit | 127)
        header.extend(struct.pack("!Q", length))

    if not masked:
        return bytes(header) + payload

    key = mask_key if mask_key is not None else os.urandom(4)
    if len(key) != 4:
        raise ValueError("WebSocket mask_key must be exactly 4 bytes")
    header.extend(key)
    masked_payload = bytes(b ^ key[i & 3] for i, b in enumerate(payload))
    return bytes(header) + masked_payload


def decode_ws_frame(buf: bytes) -> Optional[Tuple[bool, int, bytes, int]]:
    """Decode one RFC 6455 frame from buf.

    Returns (fin, opcode, payload, consumed_bytes) or None if buf is incomplete.
    """
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    fin = (b0 & 0x80) != 0
    opcode = b0 & 0x0F
    masked = (b1 & 0x80) != 0
    length = b1 & 0x7F
    offset = 2
    if length == 126:
        if len(buf) < offset + 2:
            return None
        (length,) = struct.unpack_from("!H", buf, offset)
        offset += 2
    elif length == 127:
        if len(buf) < offset + 8:
            return None
        (length,) = struct.unpack_from("!Q", buf, offset)
        offset += 8
    mask_key = b""
    if masked:
        if len(buf) < offset + 4:
            return None
        mask_key = buf[offset : offset + 4]
        offset += 4
    if len(buf) < offset + length:
        return None
    raw_payload = buf[offset : offset + length]
    if masked:
        payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(raw_payload))
    else:
        payload = bytes(raw_payload)
    return fin, opcode, payload, offset + length


class MinimalWebSocketClient:
    """Minimal pure-stdlib RFC 6455 client supporting ws:// and wss:// (TLS)."""

    def __init__(self, url: str, connect_timeout: float = 6.0) -> None:
        self.url = url
        self.connect_timeout = connect_timeout
        self._sock: Optional[socket.socket] = None
        self._rx = bytearray()
        self._closed = False

    def connect(self) -> None:
        parsed = urllib_parse.urlparse(self.url)
        scheme = parsed.scheme.lower()
        if scheme not in ("ws", "wss"):
            raise ValueError(f"Unsupported WebSocket scheme in {self.url!r}")
        host = parsed.hostname
        if not host:
            raise ValueError(f"Missing host in WebSocket URL {self.url!r}")
        port = parsed.port or (443 if scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        raw_sock = socket.create_connection((host, port), timeout=self.connect_timeout)
        if scheme == "wss":
            ctx = ssl.create_default_context()
            sock: socket.socket = ctx.wrap_socket(raw_sock, server_hostname=host)
        else:
            sock = raw_sock
        self._sock = sock

        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        host_hdr = host if (scheme == "wss" and port == 443) or (scheme == "ws" and port == 80) else f"{host}:{port}"
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host_hdr}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"User-Agent: kash-longtail-py/0.3.0\r\n"
            f"\r\n"
        ).encode("ascii")
        sock.sendall(req)

        deadline = time.monotonic() + self.connect_timeout
        while b"\r\n\r\n" not in self._rx:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.close()
                raise TimeoutError(f"WebSocket handshake timeout for {self.url}")
            sock.settimeout(remaining)
            chunk = sock.recv(4096)
            if not chunk:
                self.close()
                raise ConnectionError(f"Connection closed during WebSocket handshake for {self.url}")
            self._rx.extend(chunk)

        hdr_end = self._rx.index(b"\r\n\r\n")
        header_bytes = bytes(self._rx[:hdr_end])
        del self._rx[: hdr_end + 4]

        header_lines = header_bytes.decode("iso-8859-1", errors="replace").split("\r\n")
        status_line = header_lines[0] if header_lines else ""
        if " 101 " not in status_line and not status_line.endswith(" 101"):
            self.close()
            raise ConnectionError(f"WebSocket upgrade rejected ({status_line!r}) for {self.url}")
        headers: Dict[str, str] = {}
        for line in header_lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        expected_accept = compute_ws_accept_key(ws_key)
        got_accept = headers.get("sec-websocket-accept", "")
        if got_accept != expected_accept:
            self.close()
            raise ConnectionError(
                f"Invalid Sec-WebSocket-Accept from {self.url}: expected {expected_accept}, got {got_accept}"
            )

    def send_text(self, text: str) -> None:
        if self._sock is None or self._closed:
            raise ConnectionError("WebSocket is not connected")
        self._sock.sendall(encode_ws_frame(text.encode("utf-8"), opcode=WS_OP_TEXT, masked=True))

    def send_json(self, obj: Any) -> None:
        self.send_text(json.dumps(obj, separators=(",", ":")))

    def recv_text(self, timeout: float = 5.0) -> Optional[str]:
        """Receive the next complete text message (handling fragmentation and ping/pong).

        Returns None on clean close or timeout expiry.
        """
        if self._sock is None or self._closed:
            return None
        deadline = time.monotonic() + max(0.05, timeout)
        frag_buf = bytearray()
        in_frag = False

        while True:
            decoded = decode_ws_frame(bytes(self._rx))
            if decoded is not None:
                fin, opcode, payload, consumed = decoded
                del self._rx[:consumed]
                if opcode == WS_OP_PING:
                    if not self._closed:
                        try:
                            self._sock.sendall(encode_ws_frame(payload, opcode=WS_OP_PONG, masked=True))
                        except OSError:
                            pass
                    continue
                if opcode == WS_OP_PONG:
                    continue
                if opcode == WS_OP_CLOSE:
                    self.close()
                    return None
                if opcode in (WS_OP_TEXT, WS_OP_BINARY):
                    if fin and not in_frag:
                        return payload.decode("utf-8", errors="replace")
                    frag_buf.clear()
                    frag_buf.extend(payload)
                    in_frag = True
                    continue
                if opcode == WS_OP_CONTINUATION and in_frag:
                    frag_buf.extend(payload)
                    if fin:
                        in_frag = False
                        return frag_buf.decode("utf-8", errors="replace")
                    continue
                continue

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            self._sock.settimeout(min(remaining, 1.0))
            try:
                chunk = self._sock.recv(8192)
            except socket.timeout:
                if time.monotonic() >= deadline:
                    return None
                continue
            except OSError:
                self.close()
                return None
            if not chunk:
                self.close()
                return None
            self._rx.extend(chunk)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._sock is not None:
            try:
                self._sock.settimeout(0.5)
                self._sock.sendall(encode_ws_frame(b"", opcode=WS_OP_CLOSE, masked=True))
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None


def parse_sse_lines(
    lines: Iterator[str],
    *,
    source: str,
) -> Iterator[Dict[str, Any]]:
    """Parse raw text/event-stream lines into structured SSE event dicts."""
    event_name = "message"
    event_id: Optional[str] = None
    data_parts: List[str] = []

    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        if line == "":
            if data_parts:
                raw_data = "\n".join(data_parts)
                try:
                    parsed: Any = json.loads(raw_data)
                except Exception:
                    parsed = {"raw": raw_data}
                yield {
                    "transport": "sse",
                    "source": source,
                    "event": event_name,
                    "id": event_id,
                    "ts_ms": int(time.time() * 1000),
                    "data": parsed,
                }
                data_parts.clear()
            event_name = "message"
            continue
        if line.startswith(":"):
            continue
        if ":" in line:
            field, value = line.split(":", 1)
            if value.startswith(" "):
                value = value[1:]
        else:
            field, value = line, ""
        if field == "event":
            event_name = value or "message"
        elif field == "data":
            data_parts.append(value)
        elif field == "id":
            event_id = value


def stream_sse(
    url: str = DEFAULT_LOCAL_SSE_URL,
    *,
    max_events: int = 0,
    duration_sec: float = 0.0,
    connect_timeout: float = 3.0,
) -> Iterator[Dict[str, Any]]:
    """Stream events from an HTTP(S) Server-Sent Events endpoint using urllib.request."""
    deadline = (time.monotonic() + duration_sec) if duration_sec > 0 else None
    req = urllib_request.Request(
        url,
        headers={
            "Accept": "text/event-stream",
            "Cache-Control": "no-cache",
            "User-Agent": "kash-longtail-py/0.3.0",
        },
        method="GET",
    )
    eff_timeout = min(connect_timeout, duration_sec) if duration_sec > 0 else connect_timeout
    resp = urllib_request.urlopen(req, timeout=max(0.5, eff_timeout))
    count = 0

    def _line_iter() -> Iterator[str]:
        while True:
            if deadline is not None:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    break
                raw_fp = getattr(resp, "fp", None)
                raw_sock = getattr(getattr(raw_fp, "raw", None), "_sock", None)
                if raw_sock is not None:
                    try:
                        raw_sock.settimeout(max(0.2, min(rem, 2.0)))
                    except OSError:
                        pass
            try:
                raw_bytes = resp.readline()
            except socket.timeout:
                if deadline is not None and time.monotonic() >= deadline:
                    break
                continue
            except OSError:
                break
            if not raw_bytes:
                break
            yield raw_bytes.decode("utf-8", errors="replace")

    try:
        for ev in parse_sse_lines(_line_iter(), source=url):
            yield ev
            count += 1
            if max_events > 0 and count >= max_events:
                break
            if deadline is not None and time.monotonic() >= deadline:
                break
    finally:
        try:
            resp.close()
        except Exception:
            pass


def build_solana_wss_subscriptions(
    monolith_program_id: str = KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
    locked_pools: Sequence[Dict[str, Any]] = LOCKED_BOUNDARY_LP_POOLS,
) -> Tuple[List[Dict[str, Any]], Dict[int, Dict[str, Any]]]:
    """Build Solana JSON-RPC WebSocket subscription requests and request-ID metadata."""
    requests: List[Dict[str, Any]] = [
        {"jsonrpc": "2.0", "id": 1, "method": "slotSubscribe", "params": []},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "logsSubscribe",
            "params": [{"mentions": [monolith_program_id]}, {"commitment": "confirmed"}],
        },
    ]
    req_meta: Dict[int, Dict[str, Any]] = {
        1: {"kind": "slot"},
        2: {"kind": "logs", "program_id": monolith_program_id},
    }
    next_id = 3
    for pool in locked_pools:
        requests.append(
            {
                "jsonrpc": "2.0",
                "id": next_id,
                "method": "accountSubscribe",
                "params": [pool["pool"], {"encoding": "base64", "commitment": "confirmed"}],
            }
        )
        req_meta[next_id] = {
            "kind": "account",
            "pool_id": pool["id"],
            "pool_label": pool["label"],
            "pool_address": pool["pool"],
        }
        next_id += 1
    return requests, req_meta


def normalize_solana_wss_message(
    msg: Dict[str, Any],
    *,
    source: str,
    sub_meta: Dict[int, Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Normalize a Solana WebSocket JSON-RPC notification into a uniform event dict."""
    method = msg.get("method")
    params = msg.get("params")
    if not isinstance(method, str) or not isinstance(params, dict):
        return None
    sub_id = params.get("subscription")
    result = params.get("result")
    ts_ms = int(time.time() * 1000)

    if method == "slotNotification" and isinstance(result, dict):
        return {
            "transport": "wss",
            "source": source,
            "event": "slot",
            "subscription": sub_id,
            "slot": result.get("slot"),
            "parent": result.get("parent"),
            "root": result.get("root"),
            "ts_ms": ts_ms,
        }

    if method == "logsNotification" and isinstance(result, dict):
        ctx = result.get("context") if isinstance(result.get("context"), dict) else {}
        val = result.get("value") if isinstance(result.get("value"), dict) else {}
        meta = sub_meta.get(int(sub_id), {}) if isinstance(sub_id, int) else {}
        return {
            "transport": "wss",
            "source": source,
            "event": "logs",
            "subscription": sub_id,
            "program_id": meta.get("program_id", KASH_PROTOCOL_DEFAULT_PROGRAM_ID),
            "slot": ctx.get("slot"),
            "signature": val.get("signature"),
            "err": val.get("err"),
            "logs": val.get("logs", []),
            "ts_ms": ts_ms,
        }

    if method == "accountNotification" and isinstance(result, dict):
        ctx = result.get("context") if isinstance(result.get("context"), dict) else {}
        val = result.get("value") if isinstance(result.get("value"), dict) else {}
        meta = sub_meta.get(int(sub_id), {}) if isinstance(sub_id, int) else {}
        raw_data = val.get("data")
        data_b64 = raw_data[0] if isinstance(raw_data, list) and raw_data else (raw_data if isinstance(raw_data, str) else "")
        try:
            data_len = len(base64.b64decode(data_b64)) if data_b64 else 0
        except Exception:
            data_len = 0
        return {
            "transport": "wss",
            "source": source,
            "event": "account",
            "subscription": sub_id,
            "pool_id": meta.get("pool_id"),
            "pool_label": meta.get("pool_label"),
            "pool_address": meta.get("pool_address"),
            "slot": ctx.get("slot"),
            "lamports": val.get("lamports"),
            "owner": val.get("owner"),
            "data_len": data_len,
            "ts_ms": ts_ms,
        }

    return {
        "transport": "wss",
        "source": source,
        "event": method,
        "subscription": sub_id,
        "ts_ms": ts_ms,
        "data": result,
    }


def stream_solana_wss(
    wss_url: str = DEFAULT_SOLANA_WSS_URL,
    *,
    monolith_program_id: str = KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
    max_events: int = 0,
    duration_sec: float = 0.0,
    connect_timeout: float = 6.0,
) -> Iterator[Dict[str, Any]]:
    """Connect to Solana mainnet WebSocket and stream slot, monolith logs, and locked LP updates."""
    deadline = (time.monotonic() + duration_sec) if duration_sec > 0 else None
    try_urls = [wss_url, FALLBACK_SOLANA_WSS_URL] if wss_url == DEFAULT_SOLANA_WSS_URL else [wss_url]

    client: Optional[MinimalWebSocketClient] = None
    active_url = wss_url
    last_err: Optional[Exception] = None
    for candidate in try_urls:
        try:
            rem_connect = min(connect_timeout, max(1.0, deadline - time.monotonic())) if deadline is not None else connect_timeout
            c = MinimalWebSocketClient(candidate, connect_timeout=rem_connect)
            c.connect()
            client = c
            active_url = candidate
            break
        except Exception as exc:
            last_err = exc
    if client is None:
        raise RuntimeError(f"Failed to connect to Solana WSS ({try_urls}): {last_err}")

    requests, req_meta = build_solana_wss_subscriptions(monolith_program_id=monolith_program_id)
    sub_meta: Dict[int, Dict[str, Any]] = {}
    count = 0

    try:
        for req_obj in requests:
            client.send_json(req_obj)

        while True:
            if deadline is not None:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    break
                wait_sec = min(rem, 2.0)
            else:
                wait_sec = 5.0
            raw_text = client.recv_text(timeout=wait_sec)
            if raw_text is None:
                if client._closed or (deadline is not None and time.monotonic() >= deadline):
                    break
                continue
            try:
                msg = json.loads(raw_text)
            except Exception:
                continue
            if not isinstance(msg, dict):
                continue
            if "id" in msg and "result" in msg and isinstance(msg["result"], int):
                req_id = msg["id"]
                if req_id in req_meta:
                    sub_meta[int(msg["result"])] = req_meta[req_id]
                continue
            ev = normalize_solana_wss_message(msg, source=active_url, sub_meta=sub_meta)
            if ev is not None:
                yield ev
                count += 1
                if max_events > 0 and count >= max_events:
                    break
                if deadline is not None and time.monotonic() >= deadline:
                    break
    finally:
        client.close()


def watch_stream(
    *,
    mode: str = "auto",
    sse_url: Optional[str] = None,
    wss_url: str = DEFAULT_SOLANA_WSS_URL,
    monolith_program_id: str = KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
    max_events: int = 0,
    duration_sec: float = 0.0,
) -> Iterator[Dict[str, Any]]:
    """Unified real-time watcher supporting mode='auto' | 'sse' | 'wss'.

    In 'auto' mode: tries local beacon SSE (http://127.0.0.1:4030/v1/stream) with a fast
    probe, then falls back seamlessly to Solana mainnet wss:// (with remote edge SSE backup).
    """
    if mode not in ("auto", "sse", "wss"):
        raise ValueError(f"Unsupported watch mode {mode!r}; expected 'auto', 'sse', or 'wss'")

    if mode == "sse":
        target = sse_url or DEFAULT_LOCAL_SSE_URL
        if sse_url is not None:
            yield from stream_sse(target, max_events=max_events, duration_sec=duration_sec)
            return
        emitted = 0
        try:
            for ev in stream_sse(DEFAULT_LOCAL_SSE_URL, max_events=max_events, duration_sec=duration_sec, connect_timeout=1.5):
                emitted += 1
                yield ev
            if emitted > 0:
                return
        except Exception:
            pass
        yield from stream_sse(DEFAULT_REMOTE_SSE_URL, max_events=max_events, duration_sec=duration_sec, connect_timeout=5.0)
        return

    if mode == "wss":
        yield from stream_solana_wss(
            wss_url=wss_url,
            monolith_program_id=monolith_program_id,
            max_events=max_events,
            duration_sec=duration_sec,
        )
        return

    # mode == "auto": local beacon SSE -> fallback Solana wss:// -> fallback remote edge SSE
    start = time.monotonic()
    local_url = sse_url or DEFAULT_LOCAL_SSE_URL
    emitted = 0
    try:
        for ev in stream_sse(local_url, max_events=max_events, duration_sec=duration_sec, connect_timeout=1.5):
            emitted += 1
            yield ev
        if emitted > 0:
            return
    except Exception:
        pass

    rem_dur = max(0.5, duration_sec - (time.monotonic() - start)) if duration_sec > 0 else 0.0
    try:
        for ev in stream_solana_wss(
            wss_url=wss_url,
            monolith_program_id=monolith_program_id,
            max_events=max_events,
            duration_sec=rem_dur,
        ):
            emitted += 1
            yield ev
        if emitted > 0:
            return
    except Exception:
        if emitted > 0:
            return
        rem_dur2 = max(0.5, duration_sec - (time.monotonic() - start)) if duration_sec > 0 else 0.0
        yield from stream_sse(DEFAULT_REMOTE_SSE_URL, max_events=max_events, duration_sec=rem_dur2, connect_timeout=5.0)


def format_watch_event(ev: Dict[str, Any]) -> str:
    """Format a normalized watch event into a single concise human-readable line."""
    transport = str(ev.get("transport", "watch")).upper()
    event = str(ev.get("event", "event"))
    if transport == "WSS" and event == "slot":
        return f"[WSS slot] slot={ev.get('slot')} parent={ev.get('parent')} root={ev.get('root')}"
    if transport == "WSS" and event == "logs":
        sig = str(ev.get("signature", ""))[:16]
        logs_cnt = len(ev.get("logs", [])) if isinstance(ev.get("logs"), list) else 0
        return f"[WSS logs] slot={ev.get('slot')} prog={str(ev.get('program_id', ''))[:8]} sig={sig}... err={ev.get('err')} lines={logs_cnt}"
    if transport == "WSS" and event == "account":
        return (
            f"[WSS acct] slot={ev.get('slot')} pool={ev.get('pool_id') or ev.get('pool_address')} "
            f"lamports={ev.get('lamports')} bytes={ev.get('data_len')}"
        )
    data = ev.get("data")
    if isinstance(data, dict):
        telem = data.get("telemetry") if isinstance(data.get("telemetry"), dict) else {}
        delta = data.get("delta") if isinstance(data.get("delta"), dict) else {}
        slot = data.get("slot") if data.get("slot") is not None else telem.get("slot")
        seq = data.get("seq") if data.get("seq") is not None else delta.get("seq")
        parts = [f"[{transport} {event}]"]
        if slot is not None:
            parts.append(f"slot={slot}")
        if seq is not None:
            parts.append(f"seq={seq}")
        if "rpcMs" in data:
            parts.append(f"rpcMs={data['rpcMs']}")
        elif "latencyMs" in telem:
            parts.append(f"latencyMs={telem['latencyMs']}")
        if "aggregateFeeVelocityUsdPerHr" in data:
            parts.append(f"vel=${data['aggregateFeeVelocityUsdPerHr']}/hr")
        if "lockedPool" in data and isinstance(data["lockedPool"], dict):
            parts.append(f"pool={data['lockedPool'].get('pair')}")
        if "orcaEdge" in data and isinstance(data["orcaEdge"], dict):
            parts.append(f"orca={data['orcaEdge'].get('pair')}")
        if len(parts) == 1:
            parts.append(json.dumps(data, separators=(",", ":"))[:120])
        return " ".join(parts)
    return f"[{transport} {event}] {str(data)[:120]}"
