# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""Messages between a web page and Python.

Page -> Python: DD.call("name", {args}) sends "dd:{id, cmd, args}"; the handler registered under
"name" gets the args as keyword arguments, and its return value (JSON) resolves the promise.
Python -> page: push(event, payload) calls the listeners of DD.on(event, fn).
Errors in the page reach debug.log through "dd_log:" messages.
"""

import json

from ..details.logic.logger import log_error, log_warn
from .trace import page_log, trace, traces_on
from .update_restart import ask_restart, is_stale_import


_PARSE_FROM = 20000


def _js(payload):
    """payload as a value in the page's script: compact single-pass JSON, wrapped in JSON.parse
    when large (~2x faster for Chromium to parse than an inline object literal)."""
    try:
        s = json.dumps(payload, separators=(",", ":"), allow_nan=False)
        strict = True
    except ValueError:
        # NaN / Infinity (a float of a chart's data) read in a script, not by JSON.parse
        s = json.dumps(payload, separators=(",", ":"))
        strict = False
    if len(s) < _PARSE_FROM or not strict:
        return s
    return "JSON.parse(" + json.dumps(s) + ")"


def dispatch_bridge_request(
    cmd,
    args,
    handler,
    *,
    background,
    eval_js,
    is_closed=None,
    log_prefix="web bridge",
    trace_prefix="bridge",
    trace_label=None,
    always_trace_cmds=(),
    on_bg_start=None,
    on_bg_done=None,
    ui_call=None,
):
    """Execute a bridge command (background or UI thread), serialize, resolve via eval_js, and log PERFTRACE."""
    import time

    t0 = time.perf_counter()
    label = trace_label if trace_label is not None else cmd

    def _closed():
        return bool(is_closed and is_closed())

    def _resolve(ok, payload):
        if _closed():
            return (0.0, 0.0, 0)
        t_s0 = time.perf_counter()
        js_val = _js(payload)
        ser_ms = 1000 * (time.perf_counter() - t_s0)
        eval_ms = eval_js(ok, js_val)
        return (ser_ms, eval_ms, len(js_val))

    if background:
        from aqt import mw
        from .ui_share import ui_first

        span = {}

        def _run():
            if _closed():
                return None
            span["start"] = time.perf_counter()
            try:
                res = ui_first(handler, **args)
                if _closed():
                    return None
                t_s0 = time.perf_counter()
                js_val = _js(res)
                span["ser_ms"] = 1000 * (time.perf_counter() - t_s0)
                span["bytes"] = len(js_val)
                return js_val
            finally:
                span["end"] = time.perf_counter()

        def _done(fut):
            t_done = time.perf_counter()
            if on_bg_done is not None:
                on_bg_done(t_done, t0)
            if _closed():
                return
            try:
                js_val = fut.result()
                if js_val is None:
                    return
                ser_ms = span.get("ser_ms", 0.0)
                nbytes = span.get("bytes", len(js_val))
                eval_ms = eval_js(True, js_val)
            except Exception as e:
                log_error(f"{log_prefix} {cmd!r}: {e!r}")
                if is_stale_import(e):
                    ask_restart(e)
                ser_ms, eval_ms, nbytes = _resolve(False, repr(e))
            ms = 1000 * (time.perf_counter() - t0)
            if traces_on() and (ms >= 15 or cmd in always_trace_cmds):
                st, en = span.get("start", t0), span.get("end", t0)
                run_only = max(0.0, 1000 * (en - st) - ser_ms)
                trace(
                    f"PERFTRACE {trace_prefix} {label} bg total={ms:.0f}ms wait={1000 * (st - t0):.0f}ms"
                    f" run={run_only:.0f}ms ser_bg={ser_ms:.1f}ms ui={1000 * (t_done - en):.0f}ms"
                    f" eval={eval_ms:.1f}ms kb={nbytes / 1024:.1f}"
                )

        if on_bg_start is not None:
            on_bg_start(t0)
        mw.taskman.run_in_background(_run, on_done=_done)
        return

    try:
        payload = ui_call(handler, **args) if ui_call is not None else handler(**args)
        ok = True
        run_ms = 1000 * (time.perf_counter() - t0)
    except Exception as e:  # the page gets the error, the log gets the trace
        log_error(f"{log_prefix} {cmd!r}: {e!r}")
        if is_stale_import(e):
            ask_restart(e)
        payload, ok = repr(e), False
        run_ms = 1000 * (time.perf_counter() - t0)
    ser_ms, eval_ms, nbytes = _resolve(ok, payload)
    total_ms = 1000 * (time.perf_counter() - t0)
    if traces_on() and total_ms >= 10:
        trace(
            f"PERFTRACE {trace_prefix} {cmd} ui total={total_ms:.0f}ms run={run_ms:.1f}ms"
            f" ser={ser_ms:.1f}ms eval={eval_ms:.1f}ms kb={nbytes / 1024:.1f}"
        )


class Bridge:
    def __init__(self, webview, owner):
        self._web = webview
        self._handlers = {}
        self._background = set()
        self._inflight = {}
        self._closed = False
        self._asks = {}
        self._ask_n = 0
        webview.set_bridge_command(self._on_message, owner)
        self.register("dialog_answer", self._dialog_answer)

    def ask(self, kind, payload, on_answer):
        """A small dialog shown in the page itself (dialogs.js DD.openDialog: "list", "int", "text", "dates",
        "confirm"), in its look, instead of a Qt window; on_answer(value) once answered (None when cancelled)."""
        self._ask_n += 1
        token = str(self._ask_n)
        self._asks.clear()  # one at a time: an older one not answered is dropped
        self._asks[token] = on_answer
        self.push("ask", {"token": token, "kind": kind, "payload": payload})

    def _dialog_answer(self, token=None, value=None):
        cb = self._asks.pop(str(token), None)
        if cb is None:
            return False
        from aqt.qt import QTimer

        def run():
            try:
                cb(value)
            except Exception as e:
                log_warn(f"bridge dialog answer: {e!r}", tag="WEB")

        QTimer.singleShot(0, run)  # after the page's call is answered
        return True

    def register(self, name, handler, background=False):
        """background=True: the handler runs off the UI thread (mw.taskman), so a slow read never freezes the
        window and its animations; the answer comes when it is done."""
        self._handlers[name] = handler
        if background:
            self._background.add(name)
        else:
            self._background.discard(name)

    def close(self):
        self._closed = True

    def _eval_js(self, request_id, ok, js_val):
        if self._closed:
            return 0.0
        import time

        t0 = time.perf_counter()
        try:
            self._web.eval(f"DD.__resolve({request_id}, {'true' if ok else 'false'}, {js_val})")
        except Exception as e:  # the page is gone
            log_warn(f"bridge resolve: {e!r}", tag="WEB")
        return 1000 * (time.perf_counter() - t0)

    def _resolve(self, request_id, ok, payload):
        if self._closed:
            return (0.0, 0.0, 0)
        import time

        t0 = time.perf_counter()
        js_val = _js(payload)
        ser_ms = 1000 * (time.perf_counter() - t0)
        eval_ms = self._eval_js(request_id, ok, js_val)
        return (ser_ms, eval_ms, len(js_val))

    def push(self, event, payload=None):
        if self._closed:
            return
        try:
            self._web.eval(f"DD.__push({json.dumps(event)}, {_js(payload)})")
        except Exception as e:
            log_warn(f"bridge push: {e!r}", tag="WEB")

    def _on_message(self, message):
        if message.startswith("dd_log:"):
            page_log(message[7:])
            return None
        if not message.startswith("dd:"):
            return None
        request = json.loads(message[3:])
        request_id = request.get("id")
        cmd = request.get("cmd")
        args = request.get("args") or {}
        handler = self._handlers.get(cmd)
        if handler is None:
            self._resolve(request_id, False, f"unknown command {cmd!r}")
            return None
        dispatch_bridge_request(
            cmd,
            args,
            handler,
            background=(cmd in self._background),
            eval_js=lambda ok, js_val: self._eval_js(request_id, ok, js_val),
            is_closed=lambda: self._closed,
            log_prefix="web bridge",
            trace_prefix="bridge",
            always_trace_cmds=("data", "zoom_stats", "adaptive", "stats", "table", "first_data"),
            on_bg_start=lambda t0: self._inflight.__setitem__(request_id, (cmd, t0)),
            on_bg_done=lambda _t_done, _t0: self._inflight.pop(request_id, None),
        )
        return None
