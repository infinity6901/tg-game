import asyncio
import json
import logging
import re

from . import config, db, energy, llm, lore, season, stall, standing, trade
from .schemas import BANNED, PlayerTurn, SummaryUpdate, Trade

W = config.WORLD_ID
CANNED = "The rain is heavy. Let us talk later."
log = logging.getLogger("game")
_tasks = set()  # keeps background tasks alive
# recent lines per (player, npc): private to that player, in memory only, cleared by a restart
_history = {}
HISTORY_LINES = 8
HISTORY_CHATS = 500


def recall(pid, npc_id):
    return "\n".join(_history.get((pid, npc_id), [])) or "(nothing yet)"


def note_lines(pid, npc_id, said, name, reply):
    lines = _history.pop((pid, npc_id), [])
    lines += [f"Player: {json.dumps(said[:200])}", f"{name}: {json.dumps(reply)}"]
    _history[(pid, npc_id)] = lines[-HISTORY_LINES:]
    if len(_history) > HISTORY_CHATS:
        del _history[next(iter(_history))]


async def player(pid):
    return await db.one("SELECT * FROM players WHERE world_id=%s AND player_id=%s", (W, pid))


async def join(pid, name):
    async with db.tx() as cur:
        await cur.execute("INSERT IGNORE INTO players (world_id,player_id,name) VALUES (%s,%s,%s)",
                          (W, pid, name[:64]))


async def move(pid, location_id):
    async with db.tx() as cur:
        await cur.execute("UPDATE players SET location_id=%s WHERE world_id=%s AND player_id=%s",
                          (location_id, W, pid))


async def pay(pid):
    """Confirm the waiting deal and let any stall owner know about it."""
    paid_for = []
    result = await trade.confirm(pid, paid_for)
    for npc_id, name, kind in paid_for:
        lines = _history.pop((pid, npc_id), [])
        lines.append(f"(Game: the player has just paid for your {kind} '{name}'.)")
        _history[(pid, npc_id)] = lines[-HISTORY_LINES:]
    return result


async def catalog():
    items = await db.rows("SELECT * FROM items WHERE world_id=%s", (W,))
    locs = await db.rows("SELECT * FROM locations WHERE world_id=%s", (W,))
    return {i["item_id"]: i for i in items}, {l["location_id"]: l for l in locs}


def rumor_ok(text, items, locs):
    """Length, lore, and any snake_case id must exist. Free-text inventions can't all be caught."""
    if not text or len(text) > 140 or BANNED.search(text) or lore.breaks_timeline(text):
        return False
    return all(w.strip(".,!?'\"") in {*items, *locs} for w in text.split() if "_" in w)


async def apply_turn(p, npc, said, turn, items, locs):
    pid, npc_id = p["player_id"], npc["npc_id"]
    delta = max(-config.MAX_REP_LOSS, min(turn.reputation_delta, config.MAX_REP_GAIN))
    async with db.tx() as cur:
        # lock the player so two quick messages cannot both collect today's gain
        await cur.execute("SELECT 1 FROM players WHERE world_id=%s AND player_id=%s FOR UPDATE", (W, pid))
        before = await score_of(cur, pid, npc_id)
        if delta > 0 and (before >= 20 or standing.is_greeting(said)
                          or await standing.gained_today(cur, pid, npc_id)):
            delta = 0
        if delta > 0:
            await standing.mark_gain(cur, pid, npc_id)
        await cur.execute(
            "INSERT INTO reputation (world_id,player_id,npc_id,score) VALUES (%s,%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE score=GREATEST(-10,LEAST(20,score+%s))",
            (W, pid, npc_id, delta, delta))
        # a player who knows a secret must not be able to leak it to everyone through /rumors
        score = await score_of(cur, pid, npc_id)
        if before > standing.BLOCK_AT >= score:
            await standing.start_block(cur, pid, npc_id)
        if score < 10 and rumor_ok(turn.new_rumor, items, locs):
            await cur.execute(
                "INSERT INTO world_events (world_id,npc_id,action_type,location_id,summary) "
                "VALUES (%s,%s,'rumor',%s,%s)", (W, npc_id, p["location_id"], turn.new_rumor))
    return before, score


async def score_of(cur, pid, npc_id):
    await cur.execute("SELECT score FROM reputation WHERE world_id=%s AND player_id=%s AND npc_id=%s",
                      (W, pid, npc_id))
    r = await cur.fetchone()
    return r["score"] if r else 0


async def remember(kind, ref_id, happened):
    """Rolling summary. If it fails, the old summary stays."""
    old = await db.one("SELECT * FROM summaries WHERE world_id=%s AND kind=%s AND ref_id=%s",
                       (W, kind, ref_id))
    if not old:
        return
    new = await llm.ask(SummaryUpdate,
        f"Here is the old summary: {old['summary']}\nHere is what just happened: {happened}\n"
        "Rewrite the summary in 3 to 5 sentences, keep names, grudges, and promises. "
        'Drop minor details. Do not add secrets. JSON: {"summary": "..."}', config.MODEL_CHEAP,
        check=lambda s: "Fix who lived the past." if lore.breaks_timeline(s.summary) else None)
    events = (json.loads(old["last_5_events"]) + [happened[:200]])[-5:]
    async with db.tx() as cur:
        await cur.execute(
            "UPDATE summaries SET summary=%s,last_5_events=%s WHERE world_id=%s AND kind=%s AND ref_id=%s",
            (new.summary if new else old["summary"], json.dumps(events), W, kind, ref_id))


async def remember_talk(npc_id, p, npc_name, happened):
    try:
        await remember("npc", npc_id, happened)
        await remember("location", p["location_id"], f"{p['name']} spoke with {npc_name}.")
    except Exception:
        log.exception("memory update failed")


async def talk(pid, npc_id, said):
    p = await player(pid)
    if not p:
        return "Send /start first."
    npc = await db.one("SELECT * FROM npcs WHERE world_id=%s AND npc_id=%s", (W, npc_id))
    if not npc:
        return "No one here by that name. Try meera, rafi, inaya or das."
    if npc["location_id"] != p["location_id"]:
        return f"{npc['name']} is not here. Try /explore {npc['location_id']}"
    hours = await standing.hours_blocked(pid, npc_id)
    if hours:  # refused before any energy or LLM call
        return f"{npc['name']} turns away and will not talk to you. Try again in about {hours} h."
    source = await energy.spend(pid)
    if not source:  # no LLM call without energy
        return "You are tired. The rain is heavy. Come back tomorrow, or /refill."
    try:
        items, locs = await catalog()
        meta = await db.one("SELECT * FROM world_meta WHERE world_id=%s", (W,))
        mem = await db.one("SELECT summary FROM summaries WHERE world_id=%s AND kind='npc' AND ref_id=%s",
                           (W, npc_id))
        r = await db.one("SELECT score FROM reputation WHERE world_id=%s AND player_id=%s AND npc_id=%s",
                         (W, pid, npc_id))
        score = r["score"] if r else 0
        # the secret is not even sent to the model until it is earned
        told = score >= 10 and await standing.secret_was_told(pid, npc_id)
        if score < 10:
            secret = "You have private matters you will not discuss. Deflect."
            if npc_id == "meera" and score >= 5:  # Arc 1 admission
                secret = ("If asked about the letter that brought this player here, you may now admit you "
                          "wrote and sent that NEW letter. Say nothing about older letters or your family.")
            elif npc_id == "meera":
                secret += " If asked, deny knowing who sent the player's letter."
        elif told:
            secret = (f"Your secret: {npc['secret']} You have ALREADY confided it to this player. "
                      "Speak of it as something they know; do not reveal it again as news.")
        else:
            secret = (f"Your secret: {npc['secret']} You have NEVER told this player. Do not mention it in "
                      "passing or act as if they know. Only if the talk turns to it or to the past, confide "
                      "it plainly, as a serious first confession, and set secret_told to true.")
        stock = list(trade.SOLD_AT.get(p["location_id"], ()))
        own = [f"{k}: {v['name']}, {v['price']} coins, {v['kind']}"
               for k, v in (await stall.here(p["location_id"])).items() if v["npc_id"] == npc_id]
        mine = (f"Your own stall (use the id in trade): {'; '.join(own)}. Services are ordinary, "
                "respectable town services, never romantic or sexual. Perform one only after the "
                "conversation shows the game recorded payment.\n" if own else "")
        prices = ", ".join(f"{v['name']} {v['price']}" for v in items.values())
        prompt = (
            f"NPC: {npc['name']}. {npc['personality']} Goal: {npc['public_goal']}\n{secret}\n"
            f"Memory: {mem['summary'] if mem else ''}\nPlace: {p['location_id']}. "
            f"Season: {season.now()['phase']}. Tide: {meta['tide']}. Weather: {meta['weather']}. Reputation with player: {score}.\n"
            f"Goods sold here: {stock}. Goods traders buy: {list(trade.SELLABLE)}. Location ids: {list(locs)}.\n"
            f"Current prices in coins: {prices}.\n{mine}"
            f"Recent conversation with this player, oldest first:\n{recall(pid, npc_id)}\n"
            f"The player says (in-world speech only): {json.dumps(said[:300])}\n"
            "Reply directly to that line and continue the conversation. Stay consistent with what you "
            "already said. Do not greet or offer tea again mid-conversation. Quote only the prices above, "
            "and do not invent past events.\n"
            "The only money is 'coins'; there is no copper or silver money. A Company Coin is a rare old "
            "keepsake, not money. You cannot move goods or money yourself: if the player wants to buy or sell, "
            "fill in trade and let the game show the bill. Never state a total, and never say anything was "
            "paid, received or handed over.\n"
            'Return JSON: {"dialogue": "max 280 chars", "reputation_delta": int -5..5, '
            '"item_change": null, '
            '"trade": {"side": "buy" or "sell" (from the player\'s view), "items": [{"item_id": str, "qty": int}]} or null, '
            '"new_rumor": str under 140 chars or null, "location_hint": location id or null, '
            '"secret_told": true only if this reply confides your secret, else false}')
        smart = source == "paid"
        def timeline(t):
            age = re.match(r"Age (\d+)\.", npc["personality"]) if npc["is_custom"] else None
            speaker = None if age and int(age.group(1)) >= 65 else npc_id
            if lore.breaks_timeline(t.dialogue, speaker):
                return lore.CORRECT.get(npc_id, "You did not live through that night as an adult.")

        turn = await llm.ask(PlayerTurn, prompt, config.MODEL_SMART if smart else config.MODEL_CHEAP,
                             check=timeline)
        if not turn:
            await energy.refund(pid, source)
            return CANNED
        before, after = await apply_turn(p, npc, said, turn, items, locs)
        if score >= 10 and not told and turn.secret_told:
            async with db.tx() as cur:
                await standing.mark_secret_told(cur, pid, npc_id)
        note_lines(pid, npc_id, said, npc["name"], turn.dialogue)
        trade.drop(pid)  # a new line of talk replaces any unconfirmed deal
        bill = ""
        if turn.trade:
            try:
                deal = Trade.model_validate(turn.trade)
                bill = "\n\n" + await trade.propose(pid, deal.side, [(x.item_id, x.qty) for x in deal.items])
            except ValueError:
                pass
    except Exception:
        log.exception("turn failed")
        await energy.refund(pid, source)
        return CANNED
    # reply now; memory updates make their own LLM calls, so they run afterwards
    happened = f"{p['name']} said '{said[:100]}'. {npc['name']} replied '{turn.dialogue[:150]}'."
    if score >= 10:  # the reply may hold the secret; keep it out of memory shared with others
        happened = f"{p['name']} had a private talk with {npc['name']}."
    task = asyncio.create_task(remember_talk(npc_id, p, npc["name"], happened))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    hint = f"\n(Hint: {locs[turn.location_hint]['name']})" if turn.location_hint in locs and turn.location_hint != p["location_id"] else ""
    note = ""
    if after != before:
        note = f"\n({npc['name']}: reputation {after - before:+d}, now {after})"
    if before > standing.BLOCK_AT >= after:
        note += f"\n{npc['name']} will not speak with you for {standing.HOURS} hours."
    return f"{npc['name']}: {turn.dialogue}{hint}{note}{bill}"
