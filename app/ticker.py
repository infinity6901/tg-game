import json
import logging
import random

from . import config, db, game, llm, lore, season
from .schemas import TickEvent, TickUpdate

W = config.WORLD_ID
log = logging.getLogger("tick")
TIDES = ["high", "ebb", "low", "flood"]
WEATHER = ["clear", "light rain", "heavy rain", "storm", "fog"]


async def run_tick(force=False):
    # GET_LOCK is server-wide, so each world gets its own name
    async with db.pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT GET_LOCK(%s, 5)", (f"world_tick_{W}",))
            if (await cur.fetchone())[0] != 1:
                return {"status": "locked"}
        try:
            return await _tick(conn, force)
        finally:
            async with conn.cursor() as cur:
                await cur.execute("SELECT RELEASE_LOCK(%s)", (f"world_tick_{W}",))


async def _tick(conn, force):
    # uses the lock-holding connection throughout the main work
    async with db.tx(conn) as cur:
        await cur.execute(
            "SELECT tide, last_tick_at > UTC_TIMESTAMP() - INTERVAL %s MINUTE AS recent "
            "FROM world_meta WHERE world_id=%s", (config.TICK_MIN_GAP_MIN, W))
        meta = await cur.fetchone()
        if meta["recent"] and not force:
            return {"status": "too_soon"}
        await cur.execute("SELECT npc_id,name,location_id FROM npcs WHERE world_id=%s "
                          "ORDER BY last_updated_at LIMIT 3", (W,))
        npcs = await cur.fetchall()
        await cur.execute("SELECT summary FROM world_events WHERE world_id=%s ORDER BY id DESC LIMIT 5", (W,))
        recent = [r["summary"] for r in await cur.fetchall()]
        for n in npcs:
            await cur.execute("SELECT summary FROM summaries WHERE world_id=%s AND kind='npc' AND ref_id=%s",
                              (W, n["npc_id"]))
            r = await cur.fetchone()
            n["memory"] = r["summary"] if r else ""
        await cur.execute("SELECT item_id,base_price FROM items WHERE world_id=%s AND base_price>0", (W,))
        items = {r["item_id"]: r["base_price"] for r in await cur.fetchall()}
        await cur.execute("SELECT location_id FROM locations WHERE world_id=%s", (W,))
        locs = {r["location_id"] for r in await cur.fetchall()}

    tide = TIDES[(TIDES.index(meta["tide"]) + 1) % 4]
    clock = season.now()
    weather = random.choices(WEATHER, clock["weights"])[0]  # backend decides, LLM only describes
    update = await llm.ask(TickUpdate, (
        f"Simulate the town. Day {clock['day']} of 30, {clock['phase']}: {clock['hint']}\n"
        f"Tide: {tide}. Weather: {weather}.\nNPCs: {json.dumps(npcs)}\n"
        f"Last events: {recent}\nLocation ids: {sorted(locs)}. Item base prices: {items}.\n"
        "Propose 1 to 3 small social events. No deaths, no secrets revealed.\n"
        'JSON: {"events":[{"npc_id":str,"action_type":"price_change|rumor|move|feud|discovery",'
        '"target_location_id":str,"summary":"max 140 chars",'
        '"price_change":{"item_id":str,"new_price":int} or null}]}'), config.MODEL_CHEAP)
    if not update:
        return {"status": "skipped"}

    valid_npcs = {n["npc_id"] for n in npcs}
    good = []
    for raw in update.events[:3]:
        try:
            e = TickEvent.model_validate(raw)
        except ValueError:
            continue
        if lore.breaks_timeline(e.summary, e.npc_id):
            log.warning("timeline flag for review: %s", e.summary)
        elif e.npc_id in valid_npcs and e.target_location_id in locs:
            good.append(e)

    async with db.tx(conn) as cur:
        for item_id, base in items.items():  # season, tide and weather set prices; events may adjust
            await cur.execute("UPDATE items SET price=%s WHERE world_id=%s AND item_id=%s",
                              (season.price(item_id, base, tide, weather, clock["shift"]), W, item_id))
        for e in good:
            await cur.execute(
                "INSERT INTO world_events (world_id,npc_id,action_type,location_id,summary) "
                "VALUES (%s,%s,%s,%s,%s)", (W, e.npc_id, e.action_type, e.target_location_id, e.summary))
            pc = e.price_change
            if e.action_type == "price_change" and pc and pc.item_id in items:
                base = items[pc.item_id]
                price = max(round(base * 0.8), min(round(base * 1.3), pc.new_price))
                await cur.execute("UPDATE items SET price=%s WHERE world_id=%s AND item_id=%s",
                                  (price, W, pc.item_id))
            if e.action_type == "move":
                await cur.execute("UPDATE npcs SET location_id=%s WHERE world_id=%s AND npc_id=%s",
                                  (e.target_location_id, W, e.npc_id))
        for n in npcs:
            await cur.execute("UPDATE npcs SET last_updated_at=UTC_TIMESTAMP() WHERE world_id=%s AND npc_id=%s",
                              (W, n["npc_id"]))
        await cur.execute("UPDATE world_meta SET last_tick_at=UTC_TIMESTAMP(),tide=%s,weather=%s "
                          "WHERE world_id=%s", (tide, weather, W))
        # keep the live schema small
        old = "FROM neel_live.world_events WHERE world_id=%s AND created_at < UTC_TIMESTAMP() - INTERVAL 7 DAY"
        await cur.execute("INSERT IGNORE INTO neel_ledger.archived_story_summaries "
                          f"(world_id,source_id,summary,happened_at) SELECT world_id,id,summary,created_at {old}", (W,))
        await cur.execute(f"DELETE {old}", (W,))

    for e in good:
        try:
            # separate short-lived connections; the lock stays on conn
            await game.remember("npc", e.npc_id, e.summary)
        except Exception:
            log.exception("memory update failed")
    return {"status": "ok", "events": len(good)}
