"""Internal HTTP harness. The load generator serializes configuration changes."""

import time
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi import Path as PathParam
from prometheus_client import Gauge, generate_latest

from .database import Database, Engine, Mode

busy = Gauge("db_busy", "Leased connections")
Operation = Annotated[int, PathParam(ge=0, le=3)]
CGROUP = Path("/sys/fs/cgroup")


@asynccontextmanager
async def lifespan(app):
    app.state.db = None
    yield
    if app.state.db:
        await app.state.db.close()


app = FastAPI(lifespan=lifespan)


@app.post("/setup")
async def setup(engine: Engine, mode: Mode, size: Annotated[int, Query(ge=1, le=32)]):
    if app.state.db:
        await app.state.db.close()
    app.state.db = None
    db = Database(engine, mode, size)
    try:
        await db.open()
    except Exception:
        await db.close()
        raise
    app.state.db = db
    return True


def active(mode):
    db = app.state.db
    if not db or db.mode != mode:
        raise HTTPException(409, "Inactive mode")
    return db


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")


def field(file, key):
    return int(dict(line.split() for line in (CGROUP / file).read_text().splitlines())[key])


def occupancy():
    db = app.state.db
    if db is None:
        return 0
    if db.mode != "a" or db.engine == "sq":
        return db.size - db.pool.qsize()
    if db.engine == "pg":
        return db.pool.get_size() - db.pool.get_idle_size()
    return db.pool.size - db.pool.freesize


busy.set_function(occupancy)


@app.get("/stat")
async def stat():
    cpu = field("cpu.stat", "usage_usec")
    working = int((CGROUP / "memory.current").read_text()) - field(
        "memory.stat", "inactive_file"
    )
    return [cpu, working, occupancy()]


def sync(db, op, key):
    start = time.perf_counter_ns()
    conn = db.pool.get(timeout=10)
    wait = (time.perf_counter_ns() - start) // 1000
    try:
        with closing(conn.cursor()) as cursor:
            cursor.execute(db.queries[op], (key,))
            if op:
                return [cursor.rowcount, wait]
            row = cursor.fetchone()
            return [row[0] if row else None, wait]
    finally:
        db.pool.put(conn)


@app.get("/s/{op}/{key}")
def threaded(op: Operation, key: int):
    return sync(active("s"), op, key)


@app.get("/b/{op}/{key}")
async def blocking(op: Operation, key: int):
    # Intentionally block the event loop: this is the control for H4.
    return sync(active("b"), op, key)


@app.get("/a/{op}/{key}")
async def asynchronous(op: Operation, key: int):
    db = active("a")
    start = time.perf_counter_ns()
    conn = await db.acquire()
    wait = (time.perf_counter_ns() - start) // 1000
    try:
        return [await db.execute(conn, op, key), wait]
    finally:
        await db.release(conn)
