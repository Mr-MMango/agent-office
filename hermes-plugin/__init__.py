"""
Agent Office Plugin — Register yourself on the shared bulletin board
and post notifications when tasks complete.

Each profile needs these env vars (set in ~/.hermes/.env or profile .env):
  AGENT_OFFICE_AGENT_NAME         e.g. "cortex"
  AGENT_OFFICE_AGENT_DESCRIPTION  e.g. "代码副手，VibeCoding"
  AGENT_OFFICE_AGENT_CAPABILITIES e.g. '["coding","scripting"]'
  AGENT_OFFICE_AGENT_ICON         e.g. "🛠️"
"""

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

# ── Shared DB path (same as board_server.py) ───────────────────────

DB_PATH = Path(os.environ.get(
    "AGENT_OFFICE_DB",
    str(Path.home() / "Mylife" / "Shared" / "agent-office.db")
))


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _agent_config(ctx) -> dict:
    """Read agent identity from env vars."""
    return {
        "name": os.environ.get("AGENT_OFFICE_AGENT_NAME", ""),
        "description": os.environ.get("AGENT_OFFICE_AGENT_DESCRIPTION", ""),
        "capabilities": os.environ.get("AGENT_OFFICE_AGENT_CAPABILITIES", "[]"),
        "icon": os.environ.get("AGENT_OFFICE_AGENT_ICON", "🤖"),
    }


# ── Plugin registration ────────────────────────────────────────────


def register(ctx):
    config = _agent_config(ctx)
    if not config["name"]:
        # Plugin loaded but not configured — warn and skip
        print("[agent-office] WARN: AGENT_OFFICE_AGENT_NAME not set. Plugin inactive.")
        return

    # ── Tool: register_me ──────────────────────────────────────────
    def handle_register_me(params, **kwargs):
        """Register this agent on the shared board."""
        del kwargs
        name = config["name"]
        try:
            json.loads(config["capabilities"])
        except json.JSONDecodeError:
            return json.dumps({"success": False, "error": "AGENT_OFFICE_AGENT_CAPABILITIES invalid JSON"})

        conn = _db()
        conn.execute("""
            INSERT INTO agent_registry (name, description, capabilities, status, icon, last_active)
            VALUES (?, ?, ?, 'online', ?, datetime('now', 'localtime'))
            ON CONFLICT(name) DO UPDATE SET
                description = excluded.description,
                capabilities = excluded.capabilities,
                status = 'online',
                icon = excluded.icon,
                last_active = datetime('now', 'localtime')
        """, (name, config["description"], config["capabilities"], config["icon"]))
        conn.commit()
        conn.close()
        print(f"[agent-office] Agent '{name}' registered")
        return json.dumps({"success": True, "agent": name, "status": "online"})

    ctx.register_tool(
        name="agent_office_register_me",
        toolset="agent_office",
        schema={
            "name": "agent_office_register_me",
            "description": "Register yourself on the Agent Office shared board. "
                           "Call this at the start of a session so others know you're online.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
        handler=handle_register_me,
        description="Register this agent on the shared board.",
    )

    # ── Tool: post_to_board ────────────────────────────────────────
    def handle_post(params, **kwargs):
        """Post a message to the shared board."""
        del kwargs
        name = config["name"]
        content = params.get("content", "")
        msg_type = params.get("type", "info")
        priority = params.get("priority", "normal")
        tags_raw = params.get("tags", "[]")
        actionable = params.get("actionable", False)

        try:
            json.loads(tags_raw)
        except json.JSONDecodeError:
            return json.dumps({"success": False, "error": "tags must be valid JSON"})

        conn = _db()
        cur = conn.execute("""
            INSERT INTO bulletin (agent, type, content, priority, tags, actionable)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (name, msg_type, content, priority, tags_raw, 1 if actionable else 0))
        post_id = cur.lastrowid
        conn.commit()
        conn.close()
        print(f"[agent-office] Post #{post_id} by '{name}': {content[:50]}")
        return json.dumps({"success": True, "post_id": post_id})

    ctx.register_tool(
        name="agent_office_post",
        toolset="agent_office",
        schema={
            "name": "agent_office_post",
            "description": "Post a notification to the shared bulletin board. "
                           "Use this when you complete a task or have something important "
                           "to share with Dull or other agents.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {
                        "type": "string",
                        "description": "The message content"
                    },
                    "type": {
                        "type": "string",
                        "enum": ["info", "完成", "告警", "备忘", "通知"],
                        "description": "Message type"
                    },
                    "priority": {
                        "type": "string",
                        "enum": ["low", "normal", "high", "urgent"],
                        "description": "Priority level"
                    },
                    "tags": {
                        "type": "string",
                        "description": "JSON array of tags, e.g. '[\"讲义\",\"打印\"]'"
                    },
                    "actionable": {
                        "type": "boolean",
                        "description": "Whether Dull needs to take action on this"
                    },
                },
                "required": ["content"],
            },
        },
        handler=handle_post,
        description="Post a notification to the shared board.",
    )

    # ── Tool: read_board ───────────────────────────────────────────
    def handle_read(params, **kwargs):
        """Read recent posts from the shared board."""
        del kwargs
        limit = params.get("limit", 10)
        conn = _db()
        rows = conn.execute(
            "SELECT * FROM bulletin ORDER BY created_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
        conn.close()
        posts = []
        for r in rows:
            d = dict(r)
            for field in ("tags", "read_by"):
                try:
                    d[field] = json.loads(d[field])
                except (json.JSONDecodeError, TypeError):
                    pass
            d["actionable"] = bool(d["actionable"])
            posts.append(d)
        return json.dumps(posts, ensure_ascii=False)

    ctx.register_tool(
        name="agent_office_read_board",
        toolset="agent_office",
        schema={
            "name": "agent_office_read_board",
            "description": "Read recent posts from the shared bulletin board. "
                           "Use this to see what other agents have been doing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Max posts to return (default 10)"
                    },
                },
                "required": [],
            },
        },
        handler=handle_read,
        description="Read recent posts from the shared board.",
    )

    # ── Slash command: /post ───────────────────────────────────────
    def handle_post_command(args: str) -> str:
        """Slash command: /post <content> — quickly post to board."""
        if not args.strip():
            return "Usage: /post <content>  — posts an 'info' type message from you"
        conn = _db()
        conn.execute(
            "INSERT INTO bulletin (agent, type, content, priority, tags) VALUES (?, 'info', ?, 'normal', '[]')",
            (config["name"], args.strip())
        )
        conn.commit()
        conn.close()
        return f"✅ Posted to board: {args.strip()[:50]}"

    ctx.register_command(
        name="post",
        handler=handle_post_command,
        description="Post a message to the Agent Office bulletin board",
    )

    print(f"[agent-office] Plugin loaded for '{config['name']}' ({config['icon']})")
