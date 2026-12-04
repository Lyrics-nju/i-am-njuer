from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
import re
from contextvars import ContextVar
from pyodide.ffi import to_js
from bundled_data import SCHEMA

class IntegrityError(Exception):
    pass

storage_context = ContextVar('njuer-cloud-storage')
rollback_requested = ContextVar('njuer-db-rollback', default=False)
DATE_FIELDS = {'happened','taken','start_date','end_date','created_at','published_at','reviewed_at','obtained_at','uploaded_at'}


class Row:
    def __init__(self,names,values):
        self.values = tuple(
            (datetime.fromisoformat(value) if len(value)>10 else date.fromisoformat(value))
            if key in DATE_FIELDS and isinstance(value,str) else value for key,value in zip(names,values))
        self.by_name = dict(zip(names,self.values))

    def __getitem__(self,key):
        return self.by_name[key] if isinstance(key,str) else self.values[key]

    def __iter__(self):
        return iter(self.values)

    def __getattr__(self,key):
        try:
            return self.by_name[key]
        except KeyError as exc:
            raise AttributeError(key) from exc


def translate(query,owner):
    query = re.sub(r"\bN(?=')", '', query.strip().rstrip(';'))
    query = re.sub(r'\bWITH\s*\(UPDLOCK,HOLDLOCK\)', '', query, flags=re.I)
    query = re.sub(r"\b(?:CROSS|OUTER) APPLY\(SELECT TOP 1 id cover FROM Photo WHERE memory_id=m\.id ORDER BY is_cover DESC,id\) p",
                   lambda m: ('LEFT JOIN' if m.group(0).startswith('OUTER') else 'JOIN') +
                   ' Photo p ON p.id=(SELECT id FROM Photo WHERE memory_id=m.id ORDER BY is_cover DESC,id LIMIT 1)', query)
    query = re.sub(r'OUTER APPLY\(SELECT MIN\(id\) cover FROM Photo WHERE memory_id=([am]\.(?:id|cover_id))\) p',
                   r'LEFT JOIN Photo p ON p.id=(SELECT MIN(id) FROM Photo WHERE memory_id=\1)',query)
    if 'JOIN Photo p ON p.id=' in query:
        query = query.replace('p.cover','p.id AS cover')
    query = re.sub(r'OFFSET (\?|\d+) ROWS FETCH NEXT (\d+) ROWS ONLY', r'LIMIT \2 OFFSET \1', query, flags=re.I)
    top = re.search(r'\bSELECT TOP (\d+) ',query,re.I)
    if top:
        query = query[:top.start()] + 'SELECT ' + query[top.end():] + f' LIMIT {top.group(1)}'
    query = re.sub(r'\bINSERT (?!INTO\b)', 'INSERT INTO ',query,flags=re.I)
    if re.search(r'\bOUTPUT inserted\.id\b',query,re.I):
        query = re.sub(r'\bOUTPUT inserted\.id\s+','',query,flags=re.I) + ' RETURNING id'
    query = re.sub(r'CONVERT\((?:bit|int),([^()]*)\)',r'CAST(\1 AS INTEGER)',query,flags=re.I)
    query = re.sub(r'DATEADD\(hour,8,([\w.]+)\)',r"datetime(\1, '+8 hours')",query,flags=re.I)
    for name, pattern in [('YEAR','%Y'),('MONTH','%m'),('DAY','%d')]:
        query = re.sub(r'\b'+name+r'\(([\w.]+)\)',rf"CAST(strftime('{pattern}',\1) AS INTEGER)",query,flags=re.I)
    query = re.sub(r'CHARINDEX\(\?,(\w+)\)',r'instr(lower(\1),lower(?))',query,flags=re.I)
    query = query.replace('NEWID()','RANDOM()')
    identifiers = []
    if 'v_my_memory' in query:
        identifiers.append(f'v_my_memory AS (SELECT id,title,body,happened,mood,location,favorite,created_at,latitude,longitude FROM Memory WHERE owner_id={int(owner or 0)})')
    if 'v_review_queue' in query:
        identifiers.append(f"v_review_queue AS (SELECT id,owner_id,kind,title,created_at FROM Proposal WHERE status='pending' AND EXISTS (SELECT 1 FROM Account WHERE role='admin' AND id={int(owner or 0)}))")
    if identifiers and query.upper().startswith('INSERT INTO ALBUMMEMORY SELECT '):
        lead,query = query.split(' SELECT ',1)
        return lead+' WITH '+', '.join(identifiers)+' SELECT '+query
    if identifiers:
        query = 'WITH ' + ', '.join(identifiers) + (', '+query[5:] if query.upper().startswith('WITH ') else ' '+query)
    return query


def normalized(value):
    if isinstance(value,(date,datetime)):
        return value.isoformat()
    if isinstance(value,Decimal):
        return float(value)
    if isinstance(value,bool):
        return int(value)
    return value


class Cursor:
    def __init__(self, cursor):
        names = tuple(cursor.columnNames)
        self.rows = []
        for values in cursor.toArray():
            fields = [values[name] for name in names]
            self.rows.append(Row(names, [v.tobytes() if isinstance(v,memoryview) else v for v in fields]))

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def __iter__(self):
        return iter(self.rows)


class Connection:
    def __init__(self,sql,owner):
        self.sql,self.owner = sql,owner

    def execute(self,query,*params):
        bound = (to_js(p).buffer if isinstance(p,bytes) else normalized(p) for p in params)
        try:
            return Cursor(self.sql.exec(translate(query,self.owner),*bound))
        except Exception as exc:
            if 'constraint' in str(exc).lower():
                raise IntegrityError(f'{query.splitlines()[0][:95]}: {exc}') from exc
            raise


def database_name():
    return 'njuer-worker'


def initialize_schema():
    sql = storage_context.get().sql
    if not sql.exec("SELECT name FROM sqlite_schema WHERE name='Account'").toArray():
        sql.exec(SCHEMA)


def connect():
    return storage_context.get().sql


@contextmanager
def transaction(owner=None):
    try:
        yield Connection(storage_context.get().sql,owner)
    except BaseException:
        rollback_requested.set(True)
        raise


def rows(conn,sql,*params):
    return conn.execute(sql,*params).fetchall()


def one(conn,sql,*params):
    return conn.execute(sql,*params).fetchone()


def insert(conn,sql,*params):
    return one(conn,sql,*params)[0]


def lock_account(conn,owner):
    one(conn,'SELECT id FROM Account WHERE id=?',owner)
