"""用于教学演示的轻量SQLite会话存储。单实例/单worker，非生产鉴权。"""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_FILE = Path(os.getenv('MVP_DB_PATH', str(Path(__file__).resolve().parent.parent/'runtime'/'cases.sqlite3')))


def init_db():
    DB_FILE.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(DB_FILE,timeout=10) as db:
        db.execute('CREATE TABLE IF NOT EXISTS cases (case_id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        db.commit()


@contextmanager
def transaction():
    init_db()
    db = sqlite3.connect(DB_FILE,timeout=10)
    try:
        db.execute('BEGIN IMMEDIATE')
        yield db
        db.commit()
    except:
        db.rollback()
        raise
    finally:
        db.close()


def get_case(case_id):
    init_db()
    with sqlite3.connect(DB_FILE, timeout=10) as db:
        row=db.execute('SELECT payload FROM cases WHERE case_id=?',(case_id,)).fetchone()
    if not row:
        raise KeyError(case_id)
    return json.loads(row[0])


def put_case(state):
    with transaction() as db:
        db.execute('INSERT OR REPLACE INTO cases VALUES (?,?)',
                   (state['id'],json.dumps(state,ensure_ascii=False)))
    return state


def update_case(case_id, operation):
    with transaction() as db:
        row=db.execute('SELECT payload FROM cases WHERE case_id=?',(case_id,)).fetchone()
        if not row:
            raise KeyError(case_id)
        state=json.loads(row[0])
        updated=operation(state)
        db.execute('UPDATE cases SET payload=? WHERE case_id=?',
                   (json.dumps(updated,ensure_ascii=False),case_id))
        return updated
