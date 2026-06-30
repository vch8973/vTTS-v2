"""SQLite-backed persistence for projects, status and exports.

Kept deliberately small: a single ``projects`` table stores the project row
plus JSON blobs for analysis and exports. A tiny ``settings`` table keeps
global app settings (used by the placeholder TikTok settings page).
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app import config

_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                source_filename TEXT NOT NULL,
                source_path TEXT NOT NULL,
                status TEXT NOT NULL,
                progress INTEGER NOT NULL DEFAULT 0,
                message TEXT NOT NULL DEFAULT '',
                error TEXT,
                analysis_json TEXT,
                exports_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )


def create_project(name: str, source_filename: str, source_path: Path) -> dict[str, Any]:
    project_id = uuid.uuid4().hex[:12]
    ts = _now()
    with _LOCK, _connect() as conn:
        conn.execute(
            """
            INSERT INTO projects
                (id, name, source_filename, source_path, status, progress,
                 message, exports_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'created', 0, '', '[]', ?, ?)
            """,
            (project_id, name, source_filename, str(source_path), ts, ts),
        )
    return get_project(project_id)  # type: ignore[return-value]


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["analysis"] = json.loads(data.pop("analysis_json")) if data.get("analysis_json") else None
    data["exports"] = json.loads(data.pop("exports_json") or "[]")
    data["has_analysis"] = data["analysis"] is not None
    data["export_count"] = len(data["exports"])
    return data


def get_project(project_id: str) -> Optional[dict[str, Any]]:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _row_to_dict(row) if row else None


def list_projects() -> list[dict[str, Any]]:
    with _LOCK, _connect() as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
    return [_row_to_dict(r) for r in rows]


def update_status(project_id: str, status: str, progress: int, message: str = "") -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE projects SET status=?, progress=?, message=?, updated_at=? WHERE id=?",
            (status, progress, message, _now(), project_id),
        )


def set_error(project_id: str, error: str) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE projects SET status='error', message=?, error=?, updated_at=? WHERE id=?",
            ("Error", error, _now(), project_id),
        )


def save_analysis(project_id: str, analysis: dict[str, Any]) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "UPDATE projects SET analysis_json=?, updated_at=? WHERE id=?",
            (json.dumps(analysis), _now(), project_id),
        )


def add_export(project_id: str, export_path: str) -> None:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT exports_json FROM projects WHERE id=?", (project_id,)).fetchone()
        exports = json.loads(row["exports_json"] or "[]") if row else []
        if export_path not in exports:
            exports.insert(0, export_path)
        conn.execute(
            "UPDATE projects SET exports_json=?, updated_at=? WHERE id=?",
            (json.dumps(exports), _now(), project_id),
        )


def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
