"""Blackboard MCP Server — Agent Office bulletin board + agent registry.

Each Hermes profile connects to this server to:
- Register itself (name, capabilities, status)
- Post messages/notifications to the shared board
- Read the board (with filtering)
- Mark messages as read

Data stored in SQLite at Mylife/Shared/agent-office.db
"""

import json
import sqlite3
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP

# ── Database setup ──────────────────────────────────────────────────────

DB_PATH = Path(os.environ.get(
    "AGENT_OFFICE_DB",
    str(Path.home() / "Mylife" / "Shared" / "agent-office.db")
))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

mcp = FastMCP("agent-office")


def get_db() -> sqlite3.Connection:
    """Get a database connection with row factory."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create tables if they don't exist."""
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS agent_registry (
            name        TEXT PRIMARY KEY,
            description TEXT NOT NULL DEFAULT '',
            capabilities TEXT NOT NULL DEFAULT '[]',
            status      TEXT NOT NULL DEFAULT 'offline'
                        CHECK(status IN ('online', 'offline', 'busy')),
            icon        TEXT NOT NULL DEFAULT '🤖',
            last_active TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS bulletin (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            agent       TEXT NOT NULL REFERENCES agent_registry(name),
            type        TEXT NOT NULL DEFAULT 'info'
                        CHECK(type IN ('info', '完成', '告警', '备忘', '通知')),
            content     TEXT NOT NULL,
            priority    TEXT NOT NULL DEFAULT 'normal'
                        CHECK(priority IN ('low', 'normal', 'high', 'urgent')),
            tags        TEXT NOT NULL DEFAULT '[]',
            read_by     TEXT NOT NULL DEFAULT '[]',
            actionable  INTEGER NOT NULL DEFAULT 0,
            created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE INDEX IF NOT EXISTS idx_bulletin_created
            ON bulletin(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_bulletin_priority
            ON bulletin(priority);
        CREATE INDEX IF NOT EXISTS idx_bulletin_agent
            ON bulletin(agent);
    """)
    conn.commit()
    conn.close()


# ── MCP Tools ───────────────────────────────────────────────────────────


@mcp.tool()
def register_agent(
    name: str,
    description: str = "",
    capabilities: str = "[]",
    icon: str = "🤖"
) -> str:
    """Register or update an agent in the registry.

    Call this at startup so the panel knows you exist.
    Sets status to 'online' and updates last_active.

    Args:
        name: Agent identifier (e.g. 'cortex', 'lilith', 'desi')
        description: One-line description of this agent's role
        capabilities: JSON array of capability strings (e.g. '["coding","scripting"]')
        icon: Emoji icon for the agent
    """
    # Validate capabilities is valid JSON
    try:
        json.loads(capabilities)
    except json.JSONDecodeError:
        return json.dumps({"success": False, "error": "capabilities must be valid JSON array"})

    conn = get_db()
    conn.execute("""
        INSERT INTO agent_registry (name, description, capabilities, status, icon, last_active)
        VALUES (?, ?, ?, 'online', ?, datetime('now', 'localtime'))
        ON CONFLICT(name) DO UPDATE SET
            description = excluded.description,
            capabilities = excluded.capabilities,
            status = 'online',
            icon = excluded.icon,
            last_active = datetime('now', 'localtime')
    """, (name, description, capabilities, icon))
    conn.commit()
    conn.close()
    return json.dumps({"success": True, "agent": name, "status": "online"})


@mcp.tool()
def list_agents() -> str:
    """List all registered agents with their current status and capabilities."""
    conn = get_db()
    rows = conn.execute("SELECT * FROM agent_registry ORDER BY name").fetchall()
    conn.close()
    agents = [dict(r) for r in rows]
    # Parse JSON fields for cleaner output
    for a in agents:
        try:
            a["capabilities"] = json.loads(a["capabilities"])
        except (json.JSONDecodeError, TypeError):
            pass
    return json.dumps(agents, ensure_ascii=False)


@mcp.tool()
def set_status(name: str, status: str) -> str:
    """Update an agent's status.

    Args:
        name: Agent name
        status: One of: online, offline, busy
    """
    if status not in ("online", "offline", "busy"):
        return json.dumps({"success": False, "error": "status must be online/offline/busy"})

    conn = get_db()
    cur = conn.execute(
        "UPDATE agent_registry SET status=?, last_active=datetime('now','localtime') WHERE name=?",
        (status, name)
    )
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        return json.dumps({"success": False, "error": f"Agent '{name}' not found"})
    return json.dumps({"success": True, "agent": name, "status": status})


@mcp.tool()
def post_to_board(
    agent: str,
    content: str,
    type: str = "info",
    priority: str = "normal",
    tags: str = "[]",
    actionable: bool = False,
) -> str:
    """Post a message to the bulletin board.

    Call this when an agent completes a task or has something important to share.

    Args:
        agent: Your agent name (must match a registered agent)
        content: The message content
        type: Message type: info, 完成, 告警, 备忘, 通知
        priority: Priority level: low, normal, high, urgent
        tags: JSON array of tags (e.g. '["讲义","打印"]')
        actionable: Whether this post requires Dull to take action
    """
    try:
        json.loads(tags)
    except json.JSONDecodeError:
        return json.dumps({"success": False, "error": "tags must be valid JSON array"})

    conn = get_db()
    # Verify agent exists
    agent_row = conn.execute(
        "SELECT name FROM agent_registry WHERE name=?", (agent,)
    ).fetchone()
    if not agent_row:
        conn.close()
        return json.dumps({"success": False, "error": f"Agent '{agent}' not registered. Call register_agent first."})

    cur = conn.execute("""
        INSERT INTO bulletin (agent, type, content, priority, tags, actionable)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (agent, type, content, priority, tags, 1 if actionable else 0))
    post_id = cur.lastrowid
    conn.commit()
    conn.close()
    return json.dumps({"success": True, "post_id": post_id})


@mcp.tool()
def get_board(
    limit: int = 20,
    agent_filter: str = "",
    priority_filter: str = "",
    type_filter: str = "",
    unread_only: bool = False,
    reader: str = "",
) -> str:
    """Read posts from the bulletin board.

    Args:
        limit: Max number of posts (default 20)
        agent_filter: Filter by agent name (optional)
        priority_filter: Filter by priority (low/normal/high/urgent, optional)
        type_filter: Filter by type (info/完成/告警/备忘/通知, optional)
        unread_only: Only show posts not read by 'reader'
        reader: Agent name to check read status against (used with unread_only)
    """
    conn = get_db()
    conditions = []
    params = []

    if agent_filter:
        conditions.append("agent = ?")
        params.append(agent_filter)
    if priority_filter:
        conditions.append("priority = ?")
        params.append(priority_filter)
    if type_filter:
        conditions.append("type = ?")
        params.append(type_filter)
    if unread_only and reader:
        conditions.append("(read_by = '[]' OR read_by NOT LIKE ?)")
        params.append(f'%"{reader}"%')

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions)

    rows = conn.execute(
        f"SELECT * FROM bulletin {where} ORDER BY created_at DESC LIMIT ?",
        [*params, limit]
    ).fetchall()
    conn.close()

    posts = []
    for r in rows:
        post = dict(r)
        try:
            post["tags"] = json.loads(post["tags"])
        except (json.JSONDecodeError, TypeError):
            pass
        try:
            post["read_by"] = json.loads(post["read_by"])
        except (json.JSONDecodeError, TypeError):
            pass
        post["actionable"] = bool(post["actionable"])
        posts.append(post)

    return json.dumps(posts, ensure_ascii=False)


@mcp.tool()
def mark_read(post_id: int, reader: str) -> str:
    """Mark a bulletin post as read by an agent.

    Args:
        post_id: The post ID to mark
        reader: Agent name marking it as read
    """
    conn = get_db()
    row = conn.execute(
        "SELECT read_by FROM bulletin WHERE id=?", (post_id,)
    ).fetchone()
    if not row:
        conn.close()
        return json.dumps({"success": False, "error": f"Post {post_id} not found"})

    read_by = json.loads(row["read_by"]) if row["read_by"] else []
    if reader not in read_by:
        read_by.append(reader)
        conn.execute(
            "UPDATE bulletin SET read_by=? WHERE id=?",
            (json.dumps(read_by, ensure_ascii=False), post_id)
        )
        conn.commit()
    conn.close()
    return json.dumps({"success": True, "post_id": post_id, "read_by": read_by})


@mcp.tool()
def get_summary(hours: int = 24) -> str:
    """Get a summary of recent board activity.

    Args:
        hours: How many hours back to summarize (default 24)
    """
    conn = get_db()
    rows = conn.execute("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN priority IN ('high','urgent') THEN 1 ELSE 0 END) as important,
            SUM(CASE WHEN actionable = 1 THEN 1 ELSE 0 END) as actionable,
            COUNT(DISTINCT agent) as agents_active
        FROM bulletin
        WHERE created_at >= datetime('now', 'localtime', ?)
    """, (f"-{hours} hours",)).fetchone()
    conn.close()
    return json.dumps(dict(rows), ensure_ascii=False)


# ── Init on import ──────────────────────────────────────────────────────

init_db()


if __name__ == "__main__":
    mcp.run()
