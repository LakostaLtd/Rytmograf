import os
import sqlite3
from datetime import datetime

from gi.repository import GLib


def _db_path() -> str:
    data_dir = os.path.join(GLib.get_user_data_dir(), "rytmograf")
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, "history.db")


class HistoryDB:
    def __init__(self):
        self.conn = sqlite3.connect(_db_path())
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exercise_id TEXT NOT NULL,
                exercise_title TEXT NOT NULL,
                speed INTEGER NOT NULL,
                accuracy REAL NOT NULL,
                duration REAL NOT NULL,
                errors INTEGER NOT NULL,
                date TEXT NOT NULL
            )
            """
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_results_date ON results(date)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_results_exercise ON results(exercise_id)"
        )
        self.conn.commit()

    def add_result(self, exercise_id, exercise_title, speed, accuracy,
                   duration, errors):
        self.conn.execute(
            """
            INSERT INTO results
              (exercise_id, exercise_title, speed, accuracy, duration, errors, date)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exercise_id,
                exercise_title,
                int(speed),
                float(accuracy),
                float(duration),
                int(errors),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        self.conn.commit()

    def get_results(self, exercise_id=None, limit=None):
        query = "SELECT * FROM results"
        params = []
        if exercise_id:
            query += " WHERE exercise_id = ?"
            params.append(exercise_id)
        query += " ORDER BY date DESC"
        if limit:
            query += " LIMIT ?"
            params.append(int(limit))
        cur = self.conn.execute(query, params)
        return [dict(row) for row in cur.fetchall()]

    def get_all_results(self):
        cur = self.conn.execute(
            "SELECT * FROM results ORDER BY date ASC"
        )
        return [dict(row) for row in cur.fetchall()]

    def get_results_since(self, since_iso):
        cur = self.conn.execute(
            "SELECT * FROM results WHERE date >= ? ORDER BY date ASC",
            (since_iso,),
        )
        return [dict(row) for row in cur.fetchall()]

    def clear(self):
        self.conn.execute("DELETE FROM results")
        self.conn.commit()

    def get_best(self, exercise_id):
        cur = self.conn.execute(
            """
            SELECT speed, accuracy FROM results
            WHERE exercise_id = ?
            ORDER BY speed DESC, accuracy DESC
            LIMIT 1
            """,
            (exercise_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def get_global_best(self):
        cur = self.conn.execute(
            """
            SELECT speed, accuracy FROM results
            ORDER BY speed DESC, accuracy DESC
            LIMIT 1
            """
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def get_today_duration(self):
        today = datetime.now().date().isoformat()
        cur = self.conn.execute(
            "SELECT COALESCE(SUM(duration), 0) FROM results WHERE date LIKE ?",
            (today + "%",),
        )
        row = cur.fetchone()
        return float(row[0]) if row else 0.0

    def get_total_days(self):
        cur = self.conn.execute(
            "SELECT COUNT(DISTINCT substr(date, 1, 10)) FROM results"
        )
        row = cur.fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    def close(self):
        self.conn.close()
