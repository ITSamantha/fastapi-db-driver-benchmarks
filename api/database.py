"""One pool per benchmark configuration. Only use the isolated Compose databases."""

import asyncio
import os
import queue
import sqlite3
from contextlib import closing
from typing import Literal

import aiomysql
import aiosqlite
import asyncpg
import MySQLdb
import psycopg2

Engine = Literal["pg", "my", "sq"]
Mode = Literal["a", "s", "b"]
SQLITE_PATH = "/tmp/nir.db"
QUERIES = (
    "SELECT v FROM items WHERE id=?",
    "INSERT INTO items(id,v) VALUES (?,1)",
    "UPDATE items SET v=v+1 WHERE id=?",
    "DELETE FROM items WHERE id=?",
)


class Database:
    def __init__(self, engine: Engine, mode: Mode, size: int):
        self.engine = engine
        self.mode = mode
        self.size = size
        self.credentials = dict(host=engine, user="nir", password=os.environ["BENCH_PASSWORD"])
        placeholder = "?" if engine == "sq" else "$1" if (engine, mode) == ("pg", "a") else "%s"
        self.queries = [q.replace("?", placeholder) for q in QUERIES]
        self.pool = None

    def connect(self):
        if self.engine == "pg":
            conn = psycopg2.connect(**self.credentials, dbname="nir")
            conn.autocommit = True
            return conn
        if self.engine == "my":
            return MySQLdb.connect(**self.credentials, db="nir", autocommit=True)
        return sqlite3.connect(
            SQLITE_PATH, isolation_level=None, check_same_thread=False, timeout=5
        )

    def seed(self):
        with closing(self.connect()) as conn, closing(conn.cursor()) as cur:
            if self.engine == "sq":
                cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("DROP TABLE IF EXISTS items")
            cur.execute("CREATE TABLE items(id INTEGER PRIMARY KEY, v INTEGER NOT NULL)")
            for start in range(0, 10000, 1000):
                values = ",".join(f"({i},{i * 2})" for i in range(start, start + 1000))
                cur.execute("INSERT INTO items VALUES " + values)
            cur.execute("SELECT id,v FROM items ORDER BY id")
            if list(cur.fetchall()) != [(i, i * 2) for i in range(10000)]:
                raise RuntimeError("Initial dataset mismatch")

    async def open(self):
        self.seed()
        if self.mode != "a":
            self.pool = queue.Queue(self.size)
            for _ in range(self.size):
                self.pool.put(self.connect())
        elif self.engine == "sq":
            self.pool = asyncio.Queue(self.size)
            for _ in range(self.size):
                self.pool.put_nowait(
                    await aiosqlite.connect(SQLITE_PATH, isolation_level=None, timeout=5)
                )
        elif self.engine == "pg":
            self.pool = await asyncpg.create_pool(
                **self.credentials, database="nir", min_size=self.size, max_size=self.size
            )
        else:
            self.pool = await aiomysql.create_pool(
                **self.credentials,
                db="nir",
                autocommit=True,
                minsize=self.size,
                maxsize=self.size,
            )

    async def close(self):
        if self.pool is None:
            return
        if self.mode != "a":
            while not self.pool.empty():
                self.pool.get_nowait().close()
        elif self.engine == "pg":
            await self.pool.close()
        elif self.engine == "my":
            self.pool.close()
            await self.pool.wait_closed()
        else:
            while not self.pool.empty():
                await self.pool.get_nowait().close()
        self.pool = None

    async def acquire(self):
        return await (self.pool.get() if self.engine == "sq" else self.pool.acquire())

    async def release(self, conn):
        if self.engine == "pg":
            await self.pool.release(conn)
        elif self.engine == "my":
            self.pool.release(conn)
        else:
            self.pool.put_nowait(conn)

    async def execute(self, conn, op, key):
        sql = self.queries[op]
        if self.engine == "pg":
            if op == 0:
                return await conn.fetchval(sql, key)
            status = await conn.execute(sql, key)
            return int(status.split()[-1])
        cursor = await conn.cursor()
        try:
            await cursor.execute(sql, (key,))
            if op:
                return cursor.rowcount
            row = await cursor.fetchone()
            return row[0] if row else None
        finally:
            await cursor.close()
