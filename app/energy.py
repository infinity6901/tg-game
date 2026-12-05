from datetime import datetime, timezone

from . import config, db

W = config.WORLD_ID


def is_gm(pid):
    return bool(config.ADMIN_ID) and pid == config.ADMIN_ID


def today():
    return datetime.now(timezone.utc).date()


async def _row(cur, pid, day):
    """Lock today's counter, creating it with unspent paid actions carried over."""
    await cur.execute(
        "INSERT IGNORE INTO neel_ledger.daily_action_counters (world_id,player_id,day,paid) "
        "SELECT %s,%s,%s,COALESCE((SELECT paid FROM neel_ledger.daily_action_counters "
        "WHERE world_id=%s AND player_id=%s AND day<%s ORDER BY day DESC LIMIT 1),0)",
        (W, pid, day, W, pid, day))
    await cur.execute(
        "SELECT used,paid FROM neel_ledger.daily_action_counters "
        "WHERE world_id=%s AND player_id=%s AND day=%s FOR UPDATE", (W, pid, day))
    return await cur.fetchone()


async def _change(cur, pid, day, used, paid, delta, reason):
    await cur.execute(
        "UPDATE neel_ledger.daily_action_counters SET used=GREATEST(used+%s,0), paid=paid+%s "
        "WHERE world_id=%s AND player_id=%s AND day=%s", (used, paid, W, pid, day))
    await cur.execute(
        "INSERT INTO neel_ledger.energy_transactions (world_id,player_id,delta,reason) "
        "VALUES (%s,%s,%s,%s)", (W, pid, delta, reason))


async def spend(pid):
    """Returns 'free', 'paid', or None when the player is out.
    The GM gets 'gm' and is never charged."""
    if is_gm(pid):
        return "gm"
    day = today()
    async with db.tx() as cur:
        r = await _row(cur, pid, day)
        if r["used"] < config.FREE_ACTIONS:
            await _change(cur, pid, day, 1, 0, -1, "free")
            return "free"
        if r["paid"] > 0:
            await _change(cur, pid, day, 0, -1, -1, "paid")
            return "paid"
    return None


async def refund(pid, source):
    if source == "gm":
        return
    day = today()
    async with db.tx() as cur:
        await _row(cur, pid, day)
        if source == "free":
            await _change(cur, pid, day, -1, 0, 1, "refund")
        else:
            await _change(cur, pid, day, 0, 1, 1, "refund")


async def left(pid):
    day = today()
    async with db.tx() as cur:
        r = await _row(cur, pid, day)
    return max(0, config.FREE_ACTIONS - r["used"]), r["paid"]


async def credit_purchase(pid, charge_id, payload, stars):
    """Idempotent: the receipt's primary key blocks a second credit."""
    day = today()
    async with db.tx() as cur:
        await cur.execute(
            "INSERT IGNORE INTO neel_ledger.payment_receipts "
            "(telegram_payment_charge_id,world_id,player_id,payload,stars) VALUES (%s,%s,%s,%s,%s)",
            (charge_id, W, pid, payload, stars))
        if cur.rowcount == 0:
            return False
        await _row(cur, pid, day)
        await _change(cur, pid, day, 0, config.REFILL_ACTIONS, config.REFILL_ACTIONS, "stars")
    return True
