"""A character at -5 or lower refuses to talk for 24 hours, then gives one more chance."""
import math
import re

from . import config, db

W = config.WORLD_ID
BLOCK_AT = -5
SECOND_CHANCE = -4
HOURS = 24
GREETING = re.compile(
    r"\W*(hi+|hello+|hey+|namaste|salaam|yo|good\s+(morning|afternoon|evening|day))"
    r"(\s+(there|beta|meera|captain|rafi|guard|inaya|keeper|das))*\W*", re.I)


def is_greeting(text):
    return bool(GREETING.fullmatch(text.strip()))


async def secret_was_told(pid, npc_id):
    return await db.one(
        "SELECT 1 FROM neel_ledger.energy_transactions WHERE world_id=%s AND player_id=%s "
        "AND reason=%s LIMIT 1", (W, pid, f"told:{npc_id}"[:32])) is not None


async def mark_secret_told(cur, pid, npc_id):
    await cur.execute(
        "INSERT INTO neel_ledger.energy_transactions (world_id,player_id,delta,reason) "
        "VALUES (%s,%s,0,%s)", (W, pid, f"told:{npc_id}"[:32]))


async def gained_today(cur, pid, npc_id):
    await cur.execute(
        "SELECT 1 FROM neel_ledger.energy_transactions WHERE world_id=%s AND player_id=%s "
        "AND reason=%s AND created_at >= UTC_DATE() LIMIT 1", (W, pid, f"gain:{npc_id}"[:32]))
    return await cur.fetchone() is not None


async def mark_gain(cur, pid, npc_id):
    await cur.execute(
        "INSERT INTO neel_ledger.energy_transactions (world_id,player_id,delta,reason) "
        "VALUES (%s,%s,0,%s)", (W, pid, f"gain:{npc_id}"[:32]))


async def start_block(cur, pid, npc_id):
    # a zero-value ledger row records when the refusal began (no schema change needed)
    await cur.execute(
        "INSERT INTO neel_ledger.energy_transactions (world_id,player_id,delta,reason) "
        "VALUES (%s,%s,0,%s)", (W, pid, f"block:{npc_id}"[:32]))


async def hours_blocked(pid, npc_id):
    """Hours of refusal left; 0 means the player may talk. Costs no energy."""
    async with db.tx() as cur:
        await cur.execute("SELECT score FROM reputation WHERE world_id=%s AND player_id=%s "
                          "AND npc_id=%s FOR UPDATE", (W, pid, npc_id))
        r = await cur.fetchone()
        if not r or r["score"] > BLOCK_AT:
            return 0
        await cur.execute(
            "SELECT TIMESTAMPDIFF(SECOND, created_at, UTC_TIMESTAMP()) AS age "
            "FROM neel_ledger.energy_transactions WHERE world_id=%s AND player_id=%s AND reason=%s "
            "ORDER BY id DESC LIMIT 1", (W, pid, f"block:{npc_id}"[:32]))
        mark = await cur.fetchone()
        if not mark:  # shut out before this rule existed: the day starts now
            await start_block(cur, pid, npc_id)
            return HOURS
        remaining = HOURS * 3600 - mark["age"]
        if remaining > 0:
            return math.ceil(remaining / 3600)
        await cur.execute("UPDATE reputation SET score=%s WHERE world_id=%s AND player_id=%s "
                          "AND npc_id=%s", (SECOND_CHANCE, W, pid, npc_id))
    return 0
