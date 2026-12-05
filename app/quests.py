"""Arc 1 errands for Meera. Backend only (no LLM). Their reputation ignores the daily talk limit."""
from . import config, db, standing

W = config.WORLD_ID
REWARD = 2
STEPS = [
    {"key": "q:meera1", "place": "docks", "item": "sugar",
     "ask": "Meera: My sugar never came up from the docks, beta. Find it for me? (/explore docks, then /quest)",
     "found": "Behind a stack of wet jute you find Meera's sugar sack. Take it back to her.",
     "done": "Meera weighs the sack and smiles. 'You came back. Not everyone does.'"},
    {"key": "q:meera2", "place": "lighthouse", "item": None,
     "ask": "Meera: Das keeps old logs. Bring me the weather for the night the Company left. "
            "(/explore lighthouse, then /quest)",
     "found": "Das lets you copy one line of weather from an old log. Take it back to Meera.",
     "done": "Meera reads the line twice and folds it small. 'Rain. My mother always said rain.'"},
]


async def _has(cur, pid, reason):
    await cur.execute("SELECT 1 FROM neel_ledger.energy_transactions WHERE world_id=%s AND player_id=%s "
                      "AND reason=%s LIMIT 1", (W, pid, reason))
    return await cur.fetchone() is not None


async def _mark(cur, pid, reason):
    await cur.execute("INSERT INTO neel_ledger.energy_transactions (world_id,player_id,delta,reason) "
                      "VALUES (%s,%s,0,%s)", (W, pid, reason))


async def advance(pid):
    async with db.tx() as cur:
        await cur.execute("SELECT location_id FROM players WHERE world_id=%s AND player_id=%s FOR UPDATE", (W, pid))
        p = await cur.fetchone()
        if not p:
            return "Send /start first."
        await cur.execute("SELECT location_id FROM npcs WHERE world_id=%s AND npc_id='meera'", (W,))
        home = (await cur.fetchone())["location_id"]
        for step in STEPS:
            key = step["key"]
            if await _has(cur, pid, key + ":done"):
                continue
            at_meera = p["location_id"] == home
            await cur.execute("SELECT score FROM reputation WHERE world_id=%s AND player_id=%s AND npc_id='meera'", (W, pid))
            r = await cur.fetchone()
            score = r["score"] if r else 0
            if score <= standing.BLOCK_AT:
                return "Meera has no errands for you just now."
            if not await _has(cur, pid, key + ":taken"):
                if not at_meera:
                    return f"Meera may have an errand. (/explore {home}, then /quest)"
                await _mark(cur, pid, key + ":taken")
                return step["ask"]
            if not await _has(cur, pid, key + ":found"):
                if p["location_id"] != step["place"]:
                    return f"Your errand: /explore {step['place']}, then /quest."
                await _mark(cur, pid, key + ":found")
                if step["item"]:
                    await cur.execute("INSERT INTO inventories VALUES (%s,%s,%s,1) ON DUPLICATE KEY UPDATE qty=1",
                                      (W, pid, step["item"]))
                return step["found"]
            if not at_meera:
                return f"Take it to Meera. (/explore {home}, then /quest)"
            new = min(20, score + REWARD)
            await cur.execute("INSERT INTO reputation (world_id,player_id,npc_id,score) VALUES (%s,%s,'meera',%s) "
                              "ON DUPLICATE KEY UPDATE score=%s", (W, pid, new, new))
            if step["item"]:
                await cur.execute("UPDATE inventories SET qty=0 WHERE world_id=%s AND player_id=%s AND item_id=%s",
                                  (W, pid, step["item"]))
            await _mark(cur, pid, key + ":done")
            return f"{step['done']}\n(Meera: reputation {new - score:+d}, now {new})"
    return "You have finished Meera's errands."
