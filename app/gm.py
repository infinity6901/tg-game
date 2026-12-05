"""GM mode: commands only the ADMIN_ID account can use."""
import time

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from . import config, db, game, reset, season, stall, standing, ticker, trade

W = config.WORLD_ID
router = Router()
router.message.filter(F.chat.type == "private", F.from_user.id == config.ADMIN_ID)

COMMANDS = [("gm", "GM help"), ("setcoins", "Set your coins: /setcoins 100"),
            ("setrep", "Set reputation: /setrep meera 10"), ("tick", "Run the world ticker now"),
            ("setday", "Jump to a season day: /setday 21"),
            ("setitem", "Set your bag: /setitem rope 3"),
            ("setplace", "Teleport: /setplace docks"),
            ("setnpc", "Move a character: /setnpc meera docks"),
            ("setstall", "Set a stall: /setstall meera"),
            ("setprice", "Set a price: /setprice rope 9"),
            ("settide", "Set tide: /settide low"),
            ("setweather", "Set weather: /setweather storm"),
            ("update", "Update the bot from the repo"),
            ("resetme", "Reset only yourself"), ("resetworld", "Wipe the whole world"),
            ("pending", "Characters to review"), ("approve", "Approve: /approve 1"),
            ("reject", "Reject and refund: /reject 1")]


def number(text, low, high):
    try:
        return max(low, min(high, int(text)))
    except ValueError:
        return None


@router.message(Command("gm"))
async def help_(m: Message):
    await m.answer("GM mode: unlimited actions, no cooldown.\n" +
                   "\n".join(f"/{c}: {d}" for c, d in COMMANDS[1:]))


@router.message(Command("setcoins"))
async def set_coins(m: Message, command: CommandObject):
    n = number(command.args or "", 0, 1_000_000)
    if n is None:
        return await m.answer("Use: /setcoins 100")
    if not await game.player(m.from_user.id):
        return await m.answer("Send /start first.")
    async with db.tx() as cur:
        await cur.execute("UPDATE players SET coins=%s WHERE world_id=%s AND player_id=%s",
                          (n, W, m.from_user.id))
    await m.answer(f"Coins set to {n}.")


@router.message(Command("setrep"))
async def set_rep(m: Message, command: CommandObject):
    parts = (command.args or "").split()
    n = number(parts[1], -10, 20) if len(parts) == 2 else None
    if n is None:
        return await m.answer("Use: /setrep meera 10  (-10 to 20)")
    npc_id = parts[0].lower()
    if not await game.player(m.from_user.id):
        return await m.answer("Send /start first.")
    if not await db.one("SELECT 1 FROM npcs WHERE world_id=%s AND npc_id=%s", (W, npc_id)):
        return await m.answer("No such character.")
    async with db.tx() as cur:
        await cur.execute(
            "INSERT INTO reputation (world_id,player_id,npc_id,score) VALUES (%s,%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE score=%s", (W, m.from_user.id, npc_id, n, n))
        if n <= standing.BLOCK_AT:
            await standing.start_block(cur, m.from_user.id, npc_id)
    await m.answer(f"Reputation with {npc_id} set to {n}.")


@router.message(Command("setday"))
async def set_day(m: Message, command: CommandObject):
    n = number(command.args or "", 1, season.LENGTH)
    if n is None:
        return await m.answer("Use: /setday 21  (1 to 30)")
    season.set_day(n)
    await m.answer(f"Day {n}: {season.now()['phase']}. This changes the day for everyone until restart. "
                   "Send /tick to apply its weather and prices.")


CONFIRM_SECONDS = 60
_asked = {}  # which reset -> when it was requested


async def confirmed(m, command, key, warning):
    asked = _asked.pop(key, None)
    if (command.args or "").strip().lower() == "confirm" and asked and time.monotonic() - asked < CONFIRM_SECONDS:
        return True
    _asked[key] = time.monotonic()
    await m.answer(f"{warning}\nTo go ahead, send within {CONFIRM_SECONDS} seconds:\n{key} confirm")
    return False


@router.message(Command("resetme"))
async def reset_me(m: Message, command: CommandObject):
    if await confirmed(m, command, "/resetme", "This erases your coins, bag, reputation and place."):
        await reset.player(m.from_user.id)
        await m.answer("You are reset. Send /start.")


@router.message(Command("resetworld"))
async def reset_world(m: Message, command: CommandObject):
    if await confirmed(m, command, "/resetworld",
                       "This erases EVERY player, reputation, bag, rumor and memory. "
                       "Payments, paid actions and custom characters are kept."):
        await reset.world()
        await m.answer("The world is reset. Send /start.")


@router.message(Command("tick"))
async def tick(m: Message):
    await m.answer("Moving the world...")
    result = await ticker.run_tick(force=True)
    if result["status"] != "ok":
        return await m.answer(f"Tick {result['status']}.")
    await m.answer(f"Tick done: {result['events']} new event(s). See /rumors and /map.")


async def _write(query, args):
    async with db.tx() as cur:
        await cur.execute(query, args)


async def _location(text):
    key = "_".join(text.lower().split())
    return key if await db.one("SELECT 1 FROM locations WHERE world_id=%s AND location_id=%s", (W, key)) else None


@router.message(Command("setitem"))
async def set_item(m: Message, command: CommandObject):
    words = (command.args or "").lower().split()
    n = number(words.pop(), 0, 999) if len(words) >= 2 else None
    if n is None:
        return await m.answer("Use: /setitem rope 3  (0 removes it)")
    items, _ = await game.catalog()
    items.update({k: {"name": v} for k, v in (await stall.names()).items()})
    item_id = trade.find(items, " ".join(words))
    if not item_id:
        return await m.answer("No such item.")
    if not await game.player(m.from_user.id):
        return await m.answer("Send /start first.")
    await _write("INSERT INTO inventories VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE qty=%s",
                 (W, m.from_user.id, item_id, n, n))
    await m.answer(f"{items[item_id]['name']} set to {n}.")


@router.message(Command("setplace"))
async def set_place(m: Message, command: CommandObject):
    place = await _location(command.args or "")
    if not place:
        return await m.answer("Use: /setplace salt_bazaar | docks | lighthouse")
    if not await game.player(m.from_user.id):
        return await m.answer("Send /start first.")
    await game.move(m.from_user.id, place)
    await m.answer(f"You are now at {place}.")


@router.message(Command("setnpc"))
async def set_npc(m: Message, command: CommandObject):
    parts = (command.args or "").lower().split(maxsplit=1)
    place = await _location(parts[1]) if len(parts) == 2 else None
    if not place or not await db.one("SELECT 1 FROM npcs WHERE world_id=%s AND npc_id=%s", (W, parts[0])):
        return await m.answer("Use: /setnpc meera docks")
    await _write("UPDATE npcs SET location_id=%s WHERE world_id=%s AND npc_id=%s", (place, W, parts[0]))
    await m.answer(f"{parts[0]} is now at {place}.")


@router.message(Command("setstall"))
async def set_stall(m: Message, command: CommandObject):
    parts = (command.args or "").split(maxsplit=1)
    if len(parts) != 2:
        return await m.answer("Use:\n/setstall meera\nNeck massage, 5, service\nShell charm, 3, item\n\n"
                              "/setstall meera none  clears it.")
    npc_id = parts[0].lower()
    npc = await db.one("SELECT personality,is_custom FROM npcs WHERE world_id=%s AND npc_id=%s", (W, npc_id))
    if not npc:
        return await m.answer("No such character.")
    known = {"meera": 34, "rafi": 52, "inaya": 28, "das": 71}.get(npc_id)
    if npc["is_custom"]:
        known = int(npc["personality"].split(".")[0].removeprefix("Age "))
    offers, problem = stall.parse(parts[1], known)
    if problem:
        return await m.answer(problem)
    try:
        async with db.tx() as cur:
            await stall.save(cur, npc_id, offers)
    except Exception:
        return await m.answer("Run sql/07_stalls.sql first.")
    await m.answer(f"{npc_id} sells: {stall.show(offers)}")


NOTE = " The next tick may change it."


@router.message(Command("setprice"))
async def set_price(m: Message, command: CommandObject):
    words = (command.args or "").lower().split()
    n = number(words.pop(), 1, 1000) if len(words) >= 2 else None
    if n is None:
        return await m.answer("Use: /setprice rope 9")
    items, _ = await game.catalog()
    item_id = trade.find(items, " ".join(words))
    if not item_id or not items[item_id]["base_price"]:
        return await m.answer("No such market good. For stall prices use /setstall.")
    await _write("UPDATE items SET price=%s WHERE world_id=%s AND item_id=%s", (n, W, item_id))
    await m.answer(f"{items[item_id]['name']} now costs {n}." + NOTE)


async def _set_meta(m, command, column, choices):
    value = " ".join((command.args or "").lower().split())
    if value not in choices:
        return await m.answer(f"Use: /{command.command} " + " | ".join(choices))
    await _write(f"UPDATE world_meta SET {column}=%s WHERE world_id=%s", (value, W))
    await m.answer(f"{column.title()} set to {value}." + NOTE)


@router.message(Command("settide"))
async def set_tide(m: Message, command: CommandObject):
    await _set_meta(m, command, "tide", ticker.TIDES)


@router.message(Command("setweather"))
async def set_weather(m: Message, command: CommandObject):
    await _set_meta(m, command, "weather", ticker.WEATHER)
