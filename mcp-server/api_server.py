#!/usr/bin/env python3
"""
Agent Office API — lightweight HTTP server for the MVP panel.
Shares the same SQLite DB as the MCP server.
Run alongside the MCP server or standalone.
"""

import json
import sqlite3
import http.server
import urllib.parse
from pathlib import Path

DB_PATH = Path.home() / "Mylife" / "Shared" / "agent-office.db"
PORT = 3456


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


class AgentOfficeHandler(http.server.BaseHTTPRequestHandler):

    def _json(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _html(self, content, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def _serve_file(self, path):
        """Serve a static file from the panel/ directory."""
        file_path = Path(__file__).parent.parent / "panel" / path
        if not file_path.exists() or file_path.is_dir():
            self._html("<h1>404</h1>", 404)
            return
        content = file_path.read_bytes()
        ext = file_path.suffix
        mime = {
            ".html": "text/html; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".json": "application/json",
        }.get(ext, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        params = urllib.parse.parse_qs(parsed.query)

        # Static files
        if path == "/" or path == "/index.html":
            self._serve_file("index.html")
            return
        if path.startswith("/static/"):
            self._serve_file(path[8:])
            return

        # API routes
        if path == "/api/agents":
            conn = get_db()
            rows = conn.execute(
                "SELECT * FROM agent_registry ORDER BY name"
            ).fetchall()
            conn.close()
            self._json([dict(r) for r in rows])
            return

        if path == "/api/board":
            limit = int(params.get("limit", [20])[0])
            agent = params.get("agent", [None])[0]
            priority = params.get("priority", [None])[0]
            msg_type = params.get("type", [None])[0]

            conn = get_db()
            conditions = []
            args = []
            if agent:
                conditions.append("agent = ?")
                args.append(agent)
            if priority:
                conditions.append("priority = ?")
                args.append(priority)
            if msg_type:
                conditions.append("type = ?")
                args.append(msg_type)

            where = ""
            if conditions:
                where = "WHERE " + " AND ".join(conditions)

            rows = conn.execute(
                f"SELECT * FROM bulletin {where} ORDER BY created_at DESC LIMIT ?",
                [*args, limit]
            ).fetchall()
            conn.close()

            posts = []
            for r in rows:
                p = dict(r)
                for f in ("tags", "read_by"):
                    try:
                        p[f] = json.loads(p[f])
                    except (json.JSONDecodeError, TypeError):
                        pass
                p["actionable"] = bool(p["actionable"])
                posts.append(p)
            self._json(posts)
            return

        if path == "/api/summary":
            hours = int(params.get("hours", [24])[0])
            conn = get_db()
            row = conn.execute("""
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN priority IN ('high','urgent') THEN 1 ELSE 0 END) as important,
                    SUM(CASE WHEN actionable = 1 THEN 1 ELSE 0 END) as actionable,
                    COUNT(DISTINCT agent) as agents_active
                FROM bulletin
                WHERE created_at >= datetime('now', 'localtime', ?)
            """, (f"-{hours} hours",)).fetchone()
            conn.close()
            self._json(dict(row))
            return

        self._json({"error": "not found"}, 404)

    def log_message(self, format, *args):
        print(f"[api] {args[0]} {args[1]} {args[2]}")


if __name__ == "__main__":
    print(f"🧚 Agent Office API running on http://localhost:{PORT}")
    print(f"   Endpoints:")
    print(f"     GET /api/agents       — list all agents")
    print(f"     GET /api/board        — board posts (?agent=&priority=&type=&limit=)")
    print(f"     GET /api/summary      — activity summary (?hours=24)")
    print(f"   Panel: http://localhost:{PORT}/")
    server = http.server.HTTPServer(("127.0.0.1", PORT), AgentOfficeHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Shutting down")
        server.server_close()
