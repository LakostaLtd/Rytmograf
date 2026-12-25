import os
import sqlite3

from gi.repository import GLib


DECAY = 0.995
MIN_TOTAL = 10
TOP_LIMIT = 20
FLUSH_INTERVAL = 5000  # мс


def _db_path() -> str:
    data_dir = os.path.join(GLib.get_user_data_dir(), "rytmograf")
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, "history.db")


class KeyStats:
    def __init__(self):
        self.conn = sqlite3.connect(_db_path())
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
        self._pending = {}  # symbol -> [errors_delta, correct_delta]
        self._flush_timer = GLib.timeout_add(FLUSH_INTERVAL, self._on_flush_timer)

    def _init_schema(self):
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS key_stats (
                symbol TEXT PRIMARY KEY,
                errors REAL NOT NULL DEFAULT 0,
                correct REAL NOT NULL DEFAULT 0
            )
            """
        )
        self.conn.commit()

    def record_error(self, symbol: str):
        entry = self._pending.setdefault(symbol, [0.0, 0.0])
        entry[0] += 1.0

    def record_correct(self, symbol: str):
        entry = self._pending.setdefault(symbol, [0.0, 0.0])
        entry[1] += 1.0

    def _on_flush_timer(self):
        self.flush()
        return True

    def flush(self):
        if not self._pending:
            return
        try:
            for symbol, (err_delta, corr_delta) in self._pending.items():
                self.conn.execute(
                    """
                    INSERT INTO key_stats (symbol, errors, correct)
                    VALUES (?, ?, ?)
                    ON CONFLICT(symbol) DO UPDATE SET
                        errors = key_stats.errors * ? + ?,
                        correct = key_stats.correct * ? + ?
                    """,
                    (
                        symbol,
                        err_delta,
                        corr_delta,
                        DECAY,
                        err_delta,
                        DECAY,
                        corr_delta,
                    ),
                )
            self.conn.commit()
        finally:
            self._pending.clear()

    def get_heavy_keys(self, limit: int = TOP_LIMIT):
        self.flush()
        cur = self.conn.execute(
            """
            SELECT symbol, errors, correct,
                   errors * 1.0 / (errors + correct) AS rate,
                   (errors + correct) AS total
            FROM key_stats
            WHERE (errors + correct) >= ?
            ORDER BY errors DESC, rate DESC
            LIMIT ?
            """,
            (MIN_TOTAL, limit),
        )
        return [dict(row) for row in cur.fetchall()]

    def close(self):
        self.flush()
        if self._flush_timer is not None:
            GLib.source_remove(self._flush_timer)
            self._flush_timer = None
        self.conn.close()
