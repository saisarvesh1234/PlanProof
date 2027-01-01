import sqlite3
from contextlib import closing, contextmanager
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .types import Plan, Version


class BrandPreferences(BaseModel):
    model_config = ConfigDict(strict=True)
    name: str
    strategy: Literal["Balanced", "Growth", "Conservative"]
    prefer_small: bool
    avoid: list[str]


class Store:
    def __init__(self, path):
        self.path = path
        self._memory = sqlite3.connect(":memory:") if str(path) == ":memory:" else None
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                "CREATE TABLE IF NOT EXISTS plans(id INTEGER PRIMARY KEY,campaign TEXT,body TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,approved TEXT)"
            )

    @contextmanager
    def connection(self):
        """Commit or roll back, then release the file even on interrupted UI reruns."""
        if self._memory is not None:
            with self._memory as db:
                yield db
        else:
            with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
                yield db

    def save(self, campaign, plan):
        with self.connection() as db:
            return db.execute(
                "INSERT INTO plans(campaign,body) VALUES (?,?)",
                (campaign, plan.model_dump_json()),
            ).lastrowid

    def get(self, i):
        with self.connection() as db:
            row = db.execute("SELECT * FROM plans WHERE id=?", (i,)).fetchone()
        if not row:
            raise ValueError("Version unavailable")
        i, c, b, t, a = row
        return Version(
            id=i, campaign=c, plan=Plan.model_validate_json(b), created=t, approved=a
        )

    def approve(self, i):
        with self.connection() as db:
            if not db.execute(
                "UPDATE plans SET approved=CURRENT_TIMESTAMP WHERE id=? AND approved IS NULL AND id=(SELECT MAX(id) FROM plans WHERE campaign=(SELECT campaign FROM plans WHERE id=?))",
                (i, i),
            ).rowcount:
                raise ValueError("Version already approved or superseded")

    def versions(self):
        with self.connection() as db:
            return db.execute(
                "SELECT id,campaign,created,approved FROM plans ORDER BY id DESC"
            ).fetchall()

    def labels(self):
        """Use a short topic label without decoding the stored scenario arrays."""
        with self.connection() as db:
            return {
                i: str(topic).capitalize()
                for i, topic in db.execute(
                    "SELECT id, CASE WHEN json_valid(body) THEN json_extract(body, '$.brief.topics[0]') END FROM plans"
                )
                if topic
            }

    def preferences(self):
        """A workspace uses the same per-user database as its plans."""
        with self.connection() as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='preferences'"
            ).fetchone():
                return {}
            row = db.execute("SELECT body FROM preferences WHERE id=1").fetchone()
        return BrandPreferences.model_validate_json(row[0]).model_dump() if row else {}

    def save_preferences(self, name, strategy, prefer_small, avoid):
        prefs = BrandPreferences(
            name=name.strip(), strategy=strategy, prefer_small=prefer_small, avoid=avoid
        )
        with self.connection() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS preferences(id INTEGER PRIMARY KEY,body TEXT)"
            )
            db.execute(
                "INSERT OR REPLACE INTO preferences VALUES(1,?)",
                (prefs.model_dump_json(),),
            )
