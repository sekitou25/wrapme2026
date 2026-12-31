"""Opt-in SQLite contracts. Never copy a live WAL, run extensions or scan KV values."""
import contextlib
from pathlib import Path
import sqlite3
import time
from support import Invalid, reader, decode

COLUMNS = ('session_id', 'id', 'role', 'created_at', 'content')
MAX_ROWS = 50000


def stable(path):
    for suffix in ('-wal', '-shm', '-journal'):
        try:
            Path(str(path)+suffix).lstat()
        except FileNotFoundError:
            continue
        raise Invalid('sqlite_sidecar')


def read_sql(path, source):
    """Only sealed rollback-journal databases, retaining normal SQLite lock checks."""
    stable(path)
    with reader(path) as fh:
        header = fh.read(100)
        if len(header) != 100 or not header.startswith(b'SQLite format 3\x00'):
            raise Invalid('sqlite_header')
        if header[18:20] != b'\x01\x01':
            raise Invalid('sqlite_wal_or_unknown')
        stable(path)
        uri = path.absolute().as_uri() + '?mode=ro&cache=private'
        rows = []
        with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=.15)) as db:
            deadline = time.monotonic()+2
            db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA temp_store=MEMORY')
            if db.execute('PRAGMA trusted_schema').fetchone() != (0,):
                raise Invalid('sqlite_unavailable')
            db.execute('BEGIN')
            kv = path.suffix == '.vscdb'
            table = 'ItemTable' if kv else 'messages'
            spec = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not spec or not (spec[0] or '').upper().startswith('CREATE TABLE '):
                raise Invalid('unsupported_schema')
            columns = tuple(x[1] for x in db.execute('PRAGMA table_info(ItemTable)' if kv
                                                    else 'PRAGMA table_info(messages)'))
            if columns != (('key', 'value') if kv else COLUMNS):
                raise Invalid('unsupported_schema')
            if kv:
                cursor = db.execute("SELECT value FROM ItemTable WHERE key=? AND typeof(value)='text' "
                                    "AND length(CAST(value AS BLOB))<=2097152 LIMIT 2",
                                    ('wrapped.chat.v1.'+source,))
                values = cursor.fetchall()
                if len(values) != 1:
                    raise Invalid('unsupported_key')
                payload = decode(values[0][0])
                if not isinstance(payload, dict) or not isinstance(payload.get('messages'), list):
                    raise Invalid('unsupported_schema')
                rows.append(payload)
            else:
                query = ("SELECT session_id,id,role,created_at,content FROM messages "
                         "WHERE role='user' AND typeof(content)='text' "
                         "AND length(CAST(content AS BLOB))<=2097152 "
                         "AND length(session_id)<=256 AND length(id)<=256 "
                         "AND length(created_at)<=64 LIMIT 50001")
                total = 0
                for row in db.execute(query):
                    total += len(row[-1])
                    if len(rows) >= MAX_ROWS or total > 16 << 20:
                        raise Invalid('sqlite_limit')
                    rows.append(dict(zip(COLUMNS, row)))
        stable(path)
    return rows
