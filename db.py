import os
from contextlib import contextmanager
from datetime import date
import secrets

import pyodbc

# Avoid lingering session context when handing a connection back to the driver.
pyodbc.pooling = False


def connect(database='NJUMemories', autocommit=False):
    prefix = os.environ.get('NJU_SQL', 'DRIVER={ODBC Driver 18 for SQL Server};SERVER=.;Trusted_Connection=yes;TrustServerCertificate=yes')
    return pyodbc.connect(prefix.rstrip(';') + ';DATABASE=' + database, autocommit=autocommit, timeout=5)


@contextmanager
def transaction(owner=None):
    conn = connect()
    try:
        conn.execute('SET XACT_ABORT ON; SET QUOTED_IDENTIFIER ON;')
        if owner is not None:
            conn.execute("EXEC sys.sp_set_session_context @key=N'account_id',@value=?", owner)
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(conn, sql, *params):
    return conn.execute(sql, *params).fetchall()


def one(conn, sql, *params):
    return conn.execute(sql, *params).fetchone()


def insert(conn, sql, *params):
    return one(conn, sql, *params)[0]


def lock_account(conn, owner):
    one(conn, 'SELECT id FROM Account WITH (UPDLOCK,HOLDLOCK) WHERE id=?', owner)
