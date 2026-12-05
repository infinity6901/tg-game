"""Buying and selling. The model may only propose a deal; prices, coins and the bag are decided here."""
import time

from . import config, db

W = config.WORLD_ID
SOLD_AT = {"salt_bazaar": ("tea", "salt", "rope", "lamp_oil"), "docks": ("fish",)}
SELLABLE = ("salt", "fish", "rope", "lamp_oil", "company_coin")
SELL_PERCENT = 80
MAX_QTY = 20
OFFER_SECONDS = 300
_offers = {}  # player id -> waiting deal; cleared by a restart


async def _player(pid):
    return await db.one("SELECT * FROM players WHERE world_id=%s AND player_id=%s", (W, pid))


async def _items():
    return {i["item_id"]: i for i in await db.rows("SELECT * FROM items WHERE world_id=%s", (W,))}


async def _tea_free(pid):
    r = await db.one("SELECT score FROM reputation WHERE world_id=%s AND player_id=%s AND npc_id='meera'", (W, pid))
    return bool(r and r["score"] >= 10)


async def unit_price(pid, item, side):
    if side == "sell":
        return item["price"] * SELL_PERCENT // 100
    if item["item_id"] == "tea" and await _tea_free(pid):
        return 0
    return item["price"]


async def shop(pid):
    p = await _player(pid)
    if not p:
        return "Send /start first."
    items = await _items()
    stock = [items[i] for i in SOLD_AT.get(p["location_id"], ()) if i in items]
    buy = [f"  {i['item_id']}: {await unit_price(pid, i, 'buy')}" for i in stock] or ["  nothing here"]
    sell = [f"  {i}: {await unit_price(pid, items[i], 'sell')}" for i in SELLABLE if i in items]
    return (f"For sale here (coins):\n" + "\n".join(buy) + "\n\nTraders pay you:\n" + "\n".join(sell)
            + f"\n\nYou have {p['coins']} coins.\n/buy rope 2\n/sell fish 1")


async def propose(pid, side, wanted):
    """wanted: [(item_id, qty)]. Stores the deal and returns the bill to confirm."""
    _offers.pop(pid, None)
    p = await _player(pid)
    if not p:
        return "Send /start first."
    items = await _items()
    allowed = SOLD_AT.get(p["location_id"], ()) if side == "buy" else SELLABLE
    basket = {}
    for item_id, qty in wanted:
        if item_id not in items or item_id not in allowed:
            return f"You cannot {side} '{item_id}' here. See /shop."
        basket[item_id] = basket.get(item_id, 0) + qty
    if not basket or not all(1 <= q <= MAX_QTY for q in basket.values()):
        return f"Choose between 1 and {MAX_QTY} of each item."
    lines, total = [], 0
    for item_id, qty in basket.items():
        each = await unit_price(pid, items[item_id], side)
        total += each * qty
        lines.append(f"  {qty} x {items[item_id]['name']} @ {each} = {each * qty}")
    _offers[pid] = (side, basket, total, p["location_id"], time.monotonic())
    verb = "pay" if side == "buy" else "receive"
    return ("Bill:\n" + "\n".join(lines) + f"\nTotal to {verb}: {total} coins (you have {p['coins']})."
            "\nReply yes to confirm, or no to cancel.")


def waiting(pid):
    offer = _offers.get(pid)
    if offer and time.monotonic() - offer[4] > OFFER_SECONDS:
        del _offers[pid]
        return False
    return bool(offer)


def drop(pid):
    return _offers.pop(pid, None) is not None


async def confirm(pid):
    if not waiting(pid):
        return "There is no deal waiting. See /shop."
    side, basket, total, place, _ = _offers.pop(pid)  # popped first, so a double yes pays once
    items = await _items()
    now = 0
    for item_id, qty in basket.items():
        now += qty * await unit_price(pid, items[item_id], side)
    if now != total:
        return "Prices have moved.\n" + await propose(pid, side, list(basket.items()))
    async with db.tx() as cur:
        await cur.execute("SELECT coins,location_id FROM players WHERE world_id=%s AND player_id=%s FOR UPDATE", (W, pid))
        p = await cur.fetchone()
        if not p or p["location_id"] != place:
            return "You have walked away from that deal."
        if side == "buy" and p["coins"] < total:
            return f"Not enough coins: you need {total} and have {p['coins']}."
        if side == "sell":
            for item_id, qty in basket.items():
                await cur.execute("SELECT qty FROM inventories WHERE world_id=%s AND player_id=%s AND item_id=%s",
                                  (W, pid, item_id))
                have = await cur.fetchone()
                if not have or have["qty"] < qty:
                    return f"You do not have {qty} x {items[item_id]['name']}."
        sign = 1 if side == "buy" else -1
        for item_id, qty in basket.items():
            if side == "buy":
                await cur.execute("INSERT INTO inventories VALUES (%s,%s,%s,%s) "
                                  "ON DUPLICATE KEY UPDATE qty=qty+%s", (W, pid, item_id, qty, qty))
            else:
                await cur.execute("UPDATE inventories SET qty=qty-%s WHERE world_id=%s AND player_id=%s "
                                  "AND item_id=%s", (qty, W, pid, item_id))
        await cur.execute("UPDATE players SET coins=coins-%s WHERE world_id=%s AND player_id=%s",
                          (sign * total, W, pid))
    done = "Bought. Paid" if side == "buy" else "Sold. Received"
    return f"{done} {total} coins. You now have {p['coins'] - sign * total}. See /inventory."
