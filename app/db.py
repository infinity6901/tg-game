from contextlib import asynccontextmanager

import aiomysql

from . import config

pool = None


async def start():
    global pool
    pool = await aiomysql.create_pool(
        host=config.DB_HOST, port=config.DB_PORT, user=config.DB_USER,
        password=config.DB_PASSWORD, db="neel_live", charset="utf8mb4",
        minsize=2, maxsize=5, autocommit=True, pool_recycle=3600,
        init_command="SET SESSION time_zone = '+00:00'")


async def stop():
    if pool is not None:
        pool.close()
        await pool.wait_closed()


@asynccontextmanager
async def tx(conn=None):
    """Transaction. Both schemas share one instance, so it is atomic across them."""
    if conn is None:
        async with pool.acquire() as c:
            async with tx(c) as cur:
                yield cur
        return
    async with conn.cursor() as c:
        await c.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
    await conn.begin()
    try:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            yield cur
        await conn.commit()
    except BaseException:
        await conn.rollback()
        raise


async def rows(sql, args=()):
    async with pool.acquire() as c, c.cursor(aiomysql.DictCursor) as cur:
        await cur.execute(sql, args)
        return await cur.fetchall()


async def one(sql, args=()):
    result = await rows(sql, args)
    return result[0] if result else None
