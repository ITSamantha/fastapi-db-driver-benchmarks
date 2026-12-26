import asyncio,queue,sqlite3,time,os,aiosqlite,asyncpg,psycopg2,aiomysql
try: import MySQLdb
except ImportError: pass
from fastapi import FastAPI,Response
from prometheus_client import generate_latest,Gauge
from contextlib import closing
app=FastAPI()
busy=Gauge('db_busy','Leased connections')
path='/tmp/nir.db'
pool=None
def connect():
    if db=='pg':
        d=psycopg2.connect(host='pg',user='nir',password=os.environ['BENCH_PASSWORD'],dbname='nir')
        d.autocommit=True
    elif db=='my':
        d=MySQLdb.connect(host='my',user='nir',passwd=os.environ['BENCH_PASSWORD'],db='nir',autocommit=True)
    else:
        d=sqlite3.connect(path,isolation_level=None,check_same_thread=False,timeout=5)
        d.execute('pragma synchronous=FULL')
    return d
@app.get('/setup')
async def setup(engine:str,mode:str,size:int):
    global db,kind,pool,sql
    if pool:
        if kind!='a':
            while not pool.empty():pool.get().close()
        elif db=='pg':await pool.close()
        elif db=='my':
            pool.close()
            await pool.wait_closed()
        else:
            while not pool.empty():await pool.get_nowait().close()
    pool=None
    db,kind=engine,mode
    with closing(connect()) as d:
        c=d.cursor()
        if db=='sq':c.execute('pragma journal_mode=WAL')
        c.execute('drop table if exists items')
        c.execute('create table items(id integer primary key,v integer not null)')
        for k in range(0,10000,1000):
            c.execute('insert into items values '+','.join(f'({i},{i*2})' for i in range(k,k+1000)))
        c.execute('select id,v from items order by id')
        assert c.fetchall() and True
        c.execute('select id,v from items order by id')
        assert list(c.fetchall())==[(i,i*2) for i in range(10000)]
    sql=['select v from items where id=?','insert into items(id,v) values (?,1)','update items set v=v+1 where id=?','delete from items where id=?']
    if db!='sq':sql=[q.replace('?','$1' if db=='pg' and mode=='a' else '%s') for q in sql]
    if mode!='a':
        pool=queue.Queue()
        for i in range(size):pool.put(connect())
    elif db=='sq':
        pool=asyncio.Queue()
        for i in range(size):pool.put_nowait(await aiosqlite.connect(path,isolation_level=None,timeout=5))
    elif db=='pg':pool=await asyncpg.create_pool(host='pg',user='nir',password=os.environ['BENCH_PASSWORD'],database='nir',min_size=size,max_size=size)
    else:pool=await aiomysql.create_pool(host='my',user='nir',password=os.environ['BENCH_PASSWORD'],db='nir',autocommit=True,minsize=size,maxsize=size)
    return True
@app.get('/metrics')
async def metrics():return Response(generate_latest(),media_type='text/plain')
@app.get('/stat')
async def stat():
    return [int(open('/sys/fs/cgroup/cpu.stat').readline().split()[1]),int(open('/sys/fs/cgroup/memory.current').read())-int(next(x for x in open('/sys/fs/cgroup/memory.stat') if x.startswith('inactive_file ')).split()[1])]
@app.get('/s/{op}/{i}')
def sync(op:int,i:int):
    t=time.perf_counter_ns()
    d=pool.get(timeout=10)
    w=(time.perf_counter_ns()-t)//1000
    busy.inc()
    try:
        with closing(d.cursor()) as c:
            c.execute(sql[op],(i,))
            return [c.fetchone()[0] if not op else c.rowcount,w]
    finally:
        pool.put(d)
        busy.dec()
@app.get('/b/{op}/{i}')
async def blocking(op:int,i:int):return sync(op,i)
@app.get('/a/{op}/{i}')
async def aio(op:int,i:int):
    t=time.perf_counter_ns()
    d=await (pool.get() if db=='sq' else pool.acquire())
    w=(time.perf_counter_ns()-t)//1000
    busy.inc()
    try:
        if db=='pg':
            v=await d.fetchval(sql[op],i) if not op else int((await d.execute(sql[op],i)).split()[-1])
        else:
            c=await d.cursor()
            try:
                await c.execute(sql[op],(i,))
                v=(await c.fetchone())[0] if not op else c.rowcount
            finally:await c.close()
        return [v,w]
    finally:
        if db=='pg':await pool.release(d)
        elif db=='my':pool.release(d)
        else:pool.put_nowait(d)
        busy.dec()
