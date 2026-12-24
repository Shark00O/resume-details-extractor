"""The encrypted store. SQLite holds only numbers, states and sealed records; every name, text and picture is encrypted."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import zlib
from pathlib import Path

from ..security.vault import Vault

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches(id INTEGER PRIMARY KEY, created REAL NOT NULL, state TEXT NOT NULL, info BLOB);
CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY, batch INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE, kind TEXT NOT NULL, state TEXT NOT NULL,
  code TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL, pages INTEGER NOT NULL DEFAULT 0, info BLOB NOT NULL, data BLOB);
CREATE TABLE IF NOT EXISTS pages(file INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE, i INTEGER NOT NULL, text BLOB NOT NULL, image BLOB, PRIMARY KEY(file, i)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS resumes(id INTEGER PRIMARY KEY, batch INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE, file INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  first INTEGER NOT NULL, last INTEGER NOT NULL, state TEXT NOT NULL, result BLOB);
CREATE INDEX IF NOT EXISTS files_batch ON files(batch);
CREATE INDEX IF NOT EXISTS resumes_batch ON resumes(batch);
"""


class Store:
    def __init__(self, folder: Path, vault: Vault):
        folder.mkdir(parents=True, exist_ok=True)
        self.path, self.vault = folder / "store.db", vault
        self.lock = threading.RLock()
        self._open()

    def _open(self) -> None:
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=15)
        self.db.row_factory = sqlite3.Row
        for p in ("journal_mode=WAL", "synchronous=NORMAL", "secure_delete=ON", "temp_store=MEMORY", "foreign_keys=ON", "trusted_schema=OFF"):
            self.db.execute("PRAGMA " + p)
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        with self.lock:
            self.db.close()

    def _run(self, sql: str, args: tuple | dict = ()) -> int:
        """Change something; returns the number of rows changed."""
        with self.lock:
            return self.db.execute(sql, args).rowcount

    def _all(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        """Rows are collected while the lock is still held: another thread must not touch the connection in between."""
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def _one(self, sql: str, args: tuple = ()) -> sqlite3.Row | None:
        rows = self._all(sql, args)
        return rows[0] if rows else None

    def _seal(self, obj, where: str) -> bytes:
        return self.vault.seal(zlib.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode(), 6), where)

    def _unseal(self, blob: bytes | None, where: str):
        return json.loads(zlib.decompress(self.vault.open(blob, where))) if blob else None

    def _sealed_insert(self, sql: str, args: tuple, table: str, col: str, obj) -> int:
        """Insert first to learn the row number, then seal the record to that number."""
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                rid = self.db.execute(sql, args).lastrowid
                self.db.execute(f"UPDATE {table} SET {col}=? WHERE id=?", (self._seal(obj, f"{table}/{rid}"), rid))  # noqa: S608  # nosec B608 - fixed names, never user text
                self.db.execute("COMMIT")
                return rid
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    # -- batches --------------------------------------------------------------------------------
    def new_batch(self, name: str) -> int:
        return self._sealed_insert("INSERT INTO batches(created, state) VALUES(?, 'adding')", (time.time(),), "batches", "info", {"name": name})

    def batches(self) -> list[dict]:
        rows = self._all("""SELECT b.*, (SELECT COUNT(*) FROM files f WHERE f.batch=b.id AND f.kind!='zip') files, (SELECT COUNT(*) FROM resumes r WHERE r.batch=b.id) resumes,
            (SELECT COUNT(*) FROM files f WHERE f.batch=b.id AND f.state='failed') failed FROM batches b ORDER BY b.created DESC""")
        return [dict(r, info=self._unseal(r["info"], f"batches/{r['id']}") or {}) for r in rows]

    def batch_state(self, bid: int, state: str | None = None) -> str:
        if state:
            self._run("UPDATE batches SET state=? WHERE id=?", (state, bid))
            return state
        r = self._one("SELECT state FROM batches WHERE id=?", (bid,))
        return r["state"] if r else ""

    def rename_batch(self, bid: int, name: str) -> None:
        self._run("UPDATE batches SET info=? WHERE id=?", (self._seal({"name": name}, f"batches/{bid}"), bid))

    def delete_batch(self, bid: int) -> None:
        self._run("DELETE FROM batches WHERE id=?", (bid,))
        self.compact()

    def delete_older_than(self, days: int) -> int:
        n = self._run("DELETE FROM batches WHERE created<?", (time.time() - days * 86400,))
        if n:
            self.compact()
        return n

    def compact(self) -> None:
        with self.lock:
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.db.execute("VACUUM")
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    # -- files ----------------------------------------------------------------------------------
    def add_file(self, bid: int, kind: str, info: dict, data: bytes | None, state: str = "new", code: str = "") -> int:
        with self.lock:
            fid = self._sealed_insert("INSERT INTO files(batch, kind, state, code, size, info) VALUES(?,?,?,?,?,x'')", (bid, kind, state, code, len(data or b"")), "files", "info", info)
            if data is not None:
                self._run("UPDATE files SET data=? WHERE id=?", (self.vault.seal(data, f"data/{fid}"), fid))
            return fid

    def files(self, bid: int) -> list[dict]:
        rows = self._all("SELECT id, kind, state, code, size, pages, info FROM files WHERE batch=? ORDER BY id", (bid,))
        return [dict(r, info=self._unseal(r["info"], f"files/{r['id']}")) for r in rows]

    def file(self, fid: int) -> dict:
        r = self._one("SELECT id, batch, kind, state, code, size, pages, info FROM files WHERE id=?", (fid,))
        return dict(r, info=self._unseal(r["info"], f"files/{fid}"))

    def file_data(self, fid: int) -> bytes | None:
        r = self._one("SELECT data FROM files WHERE id=?", (fid,))
        return self.vault.open(r["data"], f"data/{fid}") if r and r["data"] else None

    def file_state(self, fid: int, state: str, code: str = "", pages: int | None = None, drop_data: bool = False, info: dict | None = None) -> None:
        with self.lock:
            self._run("UPDATE files SET state=?, code=?, pages=COALESCE(?, pages) WHERE id=?", (state, code, pages, fid))
            if drop_data:
                self._run("UPDATE files SET data=NULL WHERE id=?", (fid,))
            if info is not None:
                self._run("UPDATE files SET info=? WHERE id=?", (self._seal(info, f"files/{fid}"), fid))

    def remove_file(self, fid: int) -> None:
        self._run("DELETE FROM files WHERE id=?", (fid,))

    # -- pages ----------------------------------------------------------------------------------
    def add_page(self, fid: int, i: int, meta: dict, image: bytes) -> None:
        a, b = self._seal(meta, f"page/{fid}/{i}"), self.vault.seal(image, f"image/{fid}/{i}")
        self._run("INSERT OR REPLACE INTO pages(file, i, text, image) VALUES(?,?,?,?)", (fid, i, a, b))

    def clear_pages(self, fid: int) -> None:
        self._run("DELETE FROM pages WHERE file=?", (fid,))

    def page_texts(self, fid: int, first: int = 0, last: int = 1 << 30) -> list[dict]:
        rows = self._all("SELECT i, text FROM pages WHERE file=? AND i BETWEEN ? AND ? ORDER BY i", (fid, first, last))
        return [dict(self._unseal(r["text"], f"page/{fid}/{r['i']}"), i=r["i"]) for r in rows]

    def page_image(self, fid: int, i: int) -> bytes | None:
        r = self._one("SELECT image FROM pages WHERE file=? AND i=?", (fid, i))
        return self.vault.open(r["image"], f"image/{fid}/{i}") if r and r["image"] else None

    # -- resumes --------------------------------------------------------------------------------
    def set_resumes(self, bid: int, fid: int, groups: list[tuple[int, int]]) -> None:
        with self.lock:
            old = {(r["first"], r["last"]) for r in self._all("SELECT first, last FROM resumes WHERE file=?", (fid,))}
            if old == set(groups):
                return
            self.db.execute("BEGIN IMMEDIATE")
            for a, b in old - set(groups):
                self.db.execute("DELETE FROM resumes WHERE file=? AND first=? AND last=?", (fid, a, b))
            for a, b in groups:
                if (a, b) not in old:
                    self.db.execute("INSERT INTO resumes(batch, file, first, last, state) VALUES(?,?,?,?,'new')", (bid, fid, a, b))
            self.db.execute("COMMIT")

    def resumes(self, bid: int, state: str | None = None, with_result: bool = True) -> list[dict]:
        cols = "*" if with_result else "id, batch, file, first, last, state"
        q = f"SELECT {cols} FROM resumes WHERE batch=?" + (" AND state=?" if state else "") + " ORDER BY file, first"  # noqa: S608  # nosec B608 - fixed text only
        rows = self._all(q, (bid, state) if state else (bid,))
        return [dict(r, result=self._unseal(r["result"], f"resumes/{r['id']}")) if with_result else dict(r) for r in rows]

    def result(self, rid: int) -> dict | None:
        r = self._one("SELECT result FROM resumes WHERE id=?", (rid,))
        return self._unseal(r["result"], f"resumes/{rid}") if r else None

    def save_result(self, rid: int, result: dict, state: str) -> None:
        self._run("UPDATE resumes SET result=?, state=? WHERE id=?", (self._seal(result, f"resumes/{rid}"), state, rid))

    def delete_resume(self, rid: int) -> dict:
        """Returns the row so the deletion can be undone."""
        r = dict(self._one("SELECT * FROM resumes WHERE id=?", (rid,)))
        self._run("DELETE FROM resumes WHERE id=?", (rid,))
        return r

    def restore_resume(self, row: dict) -> None:
        self._run("INSERT OR IGNORE INTO resumes(id, batch, file, first, last, state, result) VALUES(:id,:batch,:file,:first,:last,:state,:result)", row)

    def counts(self, bid: int) -> dict[str, dict[str, int]]:
        return {t: {r[0]: r[1] for r in self._all(f"SELECT state, COUNT(*) FROM {t} WHERE batch=? {x} GROUP BY state", (bid,))}  # noqa: S608  # nosec B608 - fixed names
                for t, x in (("files", "AND kind!='zip'"), ("resumes", ""))}


def erase(folder: Path, vault: Vault) -> None:
    """Delete all data: the key first, so anything that could not be deleted is unreadable anyway."""
    vault.destroy()
    for name in ("store.db", "store.db-wal", "store.db-shm"):
        (folder / name).unlink(missing_ok=True)
