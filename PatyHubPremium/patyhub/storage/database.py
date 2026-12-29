"""PostgreSQL backend for the same local Store API. A dedicated DB per Central."""
import json
from contextlib import contextmanager
from ..store import Store

class PgSession:
    def __init__(self,conn):
        self.conn=conn
        self.writing=False

    def execute(self,sql,args=()):
        if sql=="BEGIN IMMEDIATE":
            self.writing=True
            return
        if self.writing and sql.startswith("SELECT doc FROM records WHERE kind=? AND id=?"):
            sql+=" FOR UPDATE"
        if sql.endswith("LIMIT ?") and args==(-1,):
            sql=sql[:-7]
            args=()
        return self.conn.execute(sql.replace("?","%s"),args)

class PostgresStore(Store):
    def __init__(self,directory,conninfo):
        from psycopg_pool import ConnectionPool
        from psycopg.rows import dict_row
        self.pool=ConnectionPool(conninfo,min_size=1,max_size=6,timeout=10,kwargs={"row_factory":dict_row})
        try:
            with self.pool.connection() as c:
                c.execute("CREATE EXTENSION IF NOT EXISTS vector")
                c.execute("CREATE TABLE IF NOT EXISTS audit(seq BIGSERIAL PRIMARY KEY,stamp TEXT,actor TEXT,tool TEXT,decision TEXT,details TEXT)")
                c.execute("""CREATE OR REPLACE FUNCTION deny_audit_change() RETURNS trigger AS $$
                    BEGIN RAISE EXCEPTION 'append-only'; END; $$ LANGUAGE plpgsql""")
                c.execute("""CREATE OR REPLACE TRIGGER no_change BEFORE DELETE OR UPDATE OR TRUNCATE ON audit
                          FOR EACH STATEMENT EXECUTE FUNCTION deny_audit_change()""")
            super().__init__(directory)
        except Exception:
            self.pool.close()
            raise

    @contextmanager
    def _conn(self):
        with self.pool.connection() as c:
            yield PgSession(c)

    def close(self):
        self.pool.close()

    def nearest(self,query,facts,model):
        from .vectors import embed
        with self.pool.connection() as c:
            c.execute("CREATE TEMP TABLE search_vectors(id TEXT,model TEXT,embedding vector) ON COMMIT DROP")
            for f in facts:
                c.execute("INSERT INTO search_vectors VALUES(%s,%s,%s::vector)",(f["id"],model,json.dumps(embed(model,f["text"]))))
            rows=c.execute("SELECT id FROM search_vectors ORDER BY embedding <=> %s::vector LIMIT 10",(json.dumps(embed(model,query)),))
            return [x["id"] for x in rows]
