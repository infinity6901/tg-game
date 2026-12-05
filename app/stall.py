"""Goods and services a character invented. Names and prices are checked here and reviewed by the GM."""
import hashlib
import logging
import re

from . import config, db
from .schemas import BANNED

W = config.WORLD_ID
log = logging.getLogger("stall")
MAX_OFFERS = 3
MAX_PRICE = 100
FORMAT = "name, price, item or service"
ADULT = re.compile(r"\b(sex(?!tant)\w*|nude\w*|naked|erotic\w*|escort\w*|porn\w*|prostitut\w*|brothel|kiss\w*|"
                   r"strip\w*|intimate|sensual\w*|happy ending|lap ?dance\w*)\b", re.I)
RESERVED = re.compile(r"\b(coins?|copper|silver|gold|money|locket|ledger|compass|key)\b", re.I)
CATALOG = {"tea", "salt", "fish", "rope", "lamp oil", "sugar"}


def parse(text, age=None):
    """Lines (or ; separated) of 'name, price, kind'. Returns (offers, None) or (None, problem)."""
    if text.strip().lower() == "none":
        return [], None
    offers, seen = [], set()
    for line in [x.strip() for x in re.split(r"[;\n]", text) if x.strip()]:
        parts = [p.strip() for p in re.split(r"[,|]", line)]
        if len(parts) != 3:
            return None, f"Write each one as: {FORMAT}. Or send none."
        name, price, kind = " ".join(parts[0].split()), parts[1], parts[2].lower()
        if not re.fullmatch(r"[A-Za-z][A-Za-z '\-]{1,29}", name):
            return None, "A name is 2 to 30 letters."
        if name.lower() in CATALOG or RESERVED.search(name):
            return None, f"'{name}' is reserved. Invent something of your own."
        if BANNED.search(name):
            return None, "That breaks the lore: no modern technology or real magic."
        if ADULT.search(name):
            return None, "That is not allowed."
        if not price.isdigit() or not 1 <= int(price) <= MAX_PRICE:
            return None, f"Price must be 1 to {MAX_PRICE} coins."
        if kind not in ("item", "service"):
            return None, "The last part must be item or service."
        if kind == "service" and age is not None and age < 18:
            return None, "Characters under 18 can sell items only."
        if name.lower() in seen:
            return None, "Each name only once."
        seen.add(name.lower())
        offers.append((name, int(price), kind))
    if not 1 <= len(offers) <= MAX_OFFERS:
        return None, f"List 1 to {MAX_OFFERS}, or send none."
    return offers, None


def show(offers):
    return "; ".join(f"{n}, {p}, {k}" for n, p, k in offers) or "none"


async def save(cur, npc_id, offers):
    """Replaces a character's stall."""
    await cur.execute("UPDATE npc_offers SET active=0 WHERE world_id=%s AND npc_id=%s", (W, npc_id))
    for name, price, kind in offers:
        item_id = "x" + hashlib.sha1(f"{npc_id}:{name.lower()}:{kind}".encode()).hexdigest()[:12]
        await cur.execute(
            "INSERT INTO npc_offers (world_id,item_id,npc_id,name,price,kind) VALUES (%s,%s,%s,%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE name=%s,price=%s,active=1", (W, item_id, npc_id, name, price, kind, name, price))


async def _rows(query, args):
    try:
        return await db.rows(query, args)
    except Exception:
        log.warning("stalls unavailable: run sql/07_stalls.sql")
        return []


async def here(location_id):
    """item_id -> offer, for every character standing at this place."""
    rows = await _rows(
        "SELECT o.*, n.name AS seller FROM npc_offers o JOIN npcs n ON n.world_id=o.world_id AND "
        "n.npc_id=o.npc_id WHERE o.world_id=%s AND o.active=1 AND n.location_id=%s ORDER BY n.name,o.name",
        (W, location_id))
    return {r["item_id"]: r for r in rows}


async def names():
    return {r["item_id"]: r["name"] for r in await _rows("SELECT item_id,name FROM npc_offers WHERE world_id=%s", (W,))}
