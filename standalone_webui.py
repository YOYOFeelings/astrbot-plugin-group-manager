from __future__ import annotations

import asyncio
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from astrbot.api import logger

try:
    from hypercorn.asyncio import serve
    from hypercorn.config import Config as HyperConfig
    from quart import Quart, Response, jsonify, redirect, request, send_from_directory
    _HAS_DEPENDENCIES = True
except ImportError:
    _HAS_DEPENDENCIES = False


class StandaloneWebUIServer:
    _SESSION_COOKIE_NAME = "gm_webui_session"
    _SESSION_TTL = timedelta(hours=24)

    def __init__(self, plugin: Any):
        self.plugin = plugin
        self.config = plugin.config
        self.webui_dir = Path(__file__).resolve().parent / "pages" / "dashboard"
        self._sessions: dict[str, datetime] = {}
        self._shutdown_event = asyncio.Event()
        self._serve_task: asyncio.Task | None = None
        self._state = "idle"

        if not _HAS_DEPENDENCIES:
            raise RuntimeError(
                "缺少依赖：hypercorn 和 quart。请执行 pip install hypercorn quart"
            )

        self.app = Quart(
            "group_manager_webui",
            static_folder=str(self.webui_dir),
            static_url_path="/static",
        )
        self._register_routes()

    def _webui_config(self) -> dict:
        return self.config.get("webui_config", {}) or {}

    def _enabled(self) -> bool:
        return bool(self._webui_config().get("webui_enabled", False))

    def _host(self) -> str:
        return str(self._webui_config().get("webui_host", "0.0.0.0"))

    def _port(self) -> int:
        return int(self._webui_config().get("webui_port", 5678))

    def _token(self) -> str:
        return str(self._webui_config().get("webui_token", "") or "")

    def _require_token(self) -> bool:
        return bool(self._token().strip())

    async def start(self) -> None:
        if not self._enabled():
            return

        if self._serve_task is not None and not self._serve_task.done():
            return

        self._shutdown_event = asyncio.Event()
        self._state = "starting"

        try:
            serve_task = asyncio.create_task(
                serve(
                    self.app,
                    self._build_hypercorn_config(),
                    shutdown_trigger=self._shutdown_trigger,
                ),
                name="group-manager-webui",
            )
            self._serve_task = serve_task
            serve_task.add_done_callback(self._on_task_done)
            await self._wait_for_ready(serve_task)
        except BaseException:
            await self._cleanup()
            raise

        self._state = "running"
        logger.info(
            f"[group_manager] 独立WebUI已启动: http://{self._host()}:{self._port()}"
        )

    async def stop(self) -> None:
        if self._serve_task is None:
            self._state = "idle"
            return

        self._state = "stopping"
        self._shutdown_event.set()

        try:
            await asyncio.wait_for(asyncio.shield(self._serve_task), timeout=8)
        except asyncio.TimeoutError:
            if not self._serve_task.done():
                self._serve_task.cancel()
                try:
                    await asyncio.shield(self._serve_task)
                except BaseException:
                    pass
        except asyncio.CancelledError:
            if not self._serve_task.done():
                self._serve_task.cancel()
                try:
                    await asyncio.shield(self._serve_task)
                except BaseException:
                    pass
        except Exception:
            pass

        self._serve_task = None
        self._state = "idle"
        logger.info("[group_manager] 独立WebUI已停止")

    async def _shutdown_trigger(self) -> None:
        await self._shutdown_event.wait()

    def _build_hypercorn_config(self) -> Any:
        config = HyperConfig()
        config.bind = [f"{self._host()}:{self._port()}"]
        config.accesslog = None
        config.errorlog = None
        return config

    async def _wait_for_ready(self, serve_task: asyncio.Task) -> None:
        for _ in range(50):
            if serve_task.done():
                exc = serve_task.exception() if not serve_task.cancelled() else None
                if exc:
                    raise exc
                raise RuntimeError("WebUI服务启动失败")
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection("127.0.0.1", self._port()),
                    timeout=0.2,
                )
                writer.close()
                await writer.wait_closed()
                return
            except Exception:
                pass
            await asyncio.sleep(0.2)
        raise RuntimeError("WebUI服务启动超时")

    async def _cleanup(self) -> None:
        self._shutdown_event.set()
        if self._serve_task is not None and not self._serve_task.done():
            self._serve_task.cancel()
            try:
                await asyncio.shield(self._serve_task)
            except BaseException:
                pass
        self._serve_task = None
        self._state = "idle"

    def _on_task_done(self, task: asyncio.Task) -> None:
        if task is None or self._serve_task is not task:
            return
        if task.cancelled():
            if self._state != "stopping":
                self._state = "idle"
            return
        exc = task.exception()
        if exc:
            if self._state != "stopping":
                self._state = "failed"
                logger.warning(f"[group_manager] WebUI服务异常退出: {exc}")
            return
        if self._state != "stopping":
            self._state = "idle"

    def _utcnow(self) -> datetime:
        return datetime.now(timezone.utc)

    def _cleanup_expired_sessions(self) -> None:
        now = self._utcnow()
        expired = [sid for sid, expiry in self._sessions.items() if expiry <= now]
        for sid in expired:
            self._sessions.pop(sid, None)

    def _create_session(self) -> str:
        self._cleanup_expired_sessions()
        session_id = secrets.token_urlsafe(32)
        self._sessions[session_id] = self._utcnow() + self._SESSION_TTL
        return session_id

    def _is_session_valid(self) -> bool:
        if not self._require_token():
            return True
        self._cleanup_expired_sessions()
        session_id = request.cookies.get(self._SESSION_COOKIE_NAME, "")
        if not session_id:
            return False
        expiry = self._sessions.get(session_id)
        if expiry is None or expiry <= self._utcnow():
            self._sessions.pop(session_id, None)
            return False
        return True

    def _is_token_matched(self, provided: str) -> bool:
        configured = self._token()
        if not configured.strip():
            return True
        return hmac.compare_digest(provided, configured)

    def _register_routes(self) -> None:
        @self.app.before_request
        async def _auth_guard():
            if request.method == "OPTIONS":
                return None
            path = request.path or ""
            if path.startswith("/static/"):
                return None
            if path in {"/login", "/api/auth/login", "/api/auth/status", "/healthz"}:
                return None
            if path.startswith("/api/"):
                if self._is_session_valid():
                    return None
                return jsonify({"status": "error", "message": "unauthorized"}), 401
            if not self._is_session_valid():
                return redirect("/login")
            return None

        @self.app.after_request
        async def _cors_headers(response: Response):
            if request.path.startswith("/api/"):
                response.headers["Access-Control-Allow-Origin"] = "*"
                response.headers["Access-Control-Allow-Headers"] = "Content-Type"
                response.headers["Access-Control-Allow-Methods"] = "GET,POST,DELETE,OPTIONS"
            return response

        @self.app.route("/", methods=["GET"])
        async def index_page():
            return await send_from_directory(str(self.webui_dir), "index.html")

        @self.app.route("/login", methods=["GET"])
        async def login_page():
            if self._is_session_valid():
                return redirect("/")
            return await send_from_directory(str(self.webui_dir), "login.html")

        @self.app.route("/healthz", methods=["GET"])
        async def healthz():
            return jsonify({"status": "ok"})

        @self.app.route("/api/auth/status", methods=["GET", "OPTIONS"])
        async def api_auth_status():
            if request.method == "OPTIONS":
                return Response(status=204)
            return jsonify({
                "status": "ok",
                "data": {
                    "require_login": self._require_token(),
                    "authenticated": self._is_session_valid(),
                },
            })

        @self.app.route("/api/auth/login", methods=["POST", "OPTIONS"])
        async def api_auth_login():
            if request.method == "OPTIONS":
                return Response(status=204)
            payload = await request.get_json(silent=True) or {}
            provided = str(payload.get("token") or "")
            if not self._is_token_matched(provided):
                return jsonify({"status": "error", "message": "令牌错误"}), 401
            session_id = self._create_session()
            response = jsonify({
                "status": "ok",
                "data": {"authenticated": True},
            })
            response.set_cookie(
                self._SESSION_COOKIE_NAME,
                session_id,
                max_age=int(self._SESSION_TTL.total_seconds()),
                httponly=True,
                samesite="Lax",
            )
            return response

        @self.app.route("/api/auth/logout", methods=["POST", "OPTIONS"])
        async def api_auth_logout():
            if request.method == "OPTIONS":
                return Response(status=204)
            session_id = request.cookies.get(self._SESSION_COOKIE_NAME, "")
            if session_id:
                self._sessions.pop(session_id, None)
            response = jsonify({"status": "ok", "data": {"authenticated": False}})
            response.delete_cookie(self._SESSION_COOKIE_NAME)
            return response

        @self.app.route("/api/groups", methods=["GET", "OPTIONS"])
        async def api_groups():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_get_groups()

        @self.app.route("/api/stats", methods=["GET", "OPTIONS"])
        async def api_stats():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_get_stats()

        @self.app.route("/api/checkin", methods=["GET", "OPTIONS"])
        async def api_checkin():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_get_checkin()

        @self.app.route("/api/profile", methods=["GET", "POST", "OPTIONS"])
        async def api_profile():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_profile()

        @self.app.route("/api/profile/settings", methods=["GET", "POST", "OPTIONS"])
        async def api_profile_settings():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_profile_settings()

        @self.app.route("/api/reports", methods=["GET", "POST", "DELETE", "OPTIONS"])
        async def api_reports():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_reports()

        @self.app.route("/api/report-stats", methods=["GET", "OPTIONS"])
        async def api_report_stats():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_report_stats()

        @self.app.route("/api/config", methods=["GET", "OPTIONS"])
        async def api_config_get():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_config_get()

        @self.app.route("/api/config", methods=["POST", "OPTIONS"])
        async def api_config_save():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_config_save()

        @self.app.route("/api/data-manage", methods=["GET", "POST", "OPTIONS"])
        async def api_data_manage():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_data_manage()

        @self.app.route("/api/sleep", methods=["GET", "POST", "OPTIONS"])
        async def api_sleep():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_sleep()

        @self.app.route("/api/data-charts", methods=["GET", "OPTIONS"])
        async def api_data_charts():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_data_charts()

        @self.app.route("/api/sensitive", methods=["GET", "POST", "OPTIONS"])
        async def api_sensitive():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_sensitive()

        @self.app.route("/api/private-config", methods=["GET", "POST", "OPTIONS"])
        async def api_private_config():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_private_config()

        @self.app.route("/api/logs", methods=["GET", "POST", "DELETE", "OPTIONS"])
        async def api_logs():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_logs()

        @self.app.route("/api/logs/config", methods=["GET", "POST", "OPTIONS"])
        async def api_logs_config():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_logs_config()

        @self.app.route("/api/logs/export", methods=["GET", "OPTIONS"])
        async def api_logs_export():
            if request.method == "OPTIONS":
                return Response(status=204)
            return await self.plugin.api_logs_export()

        @self.app.route("/<path:filename>", methods=["GET"])
        async def static_files(filename: str):
            return await send_from_directory(str(self.webui_dir), filename)
