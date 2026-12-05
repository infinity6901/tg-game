import asyncio
import logging
import time

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BotCommand, BotCommandScopeChat, LabeledPrice, Message, PreCheckoutQuery

from . import config, custom, db, energy, game, gm, quests, season, stall, trade, updater

W = config.WORLD_ID
router = Router()
router.message.filter(F.chat.type == "private")
_last = {}
_update_lock = asyncio.Lock()
_chats = {}  # player_id -> (npc_id, last message time); in memory, so a restart ends chats
CHAT_IDLE_SECONDS = 600


def chatting_with(pid):
    chat = _chats.get(pid)
    if chat and time.monotonic() - chat[1] < CHAT_IDLE_SECONDS:
        return chat[0]
    _chats.pop(pid, None)
    return None


def limited(pid):
    if energy.is_gm(pid):
        return False
    now = time.monotonic()
    if len(_last) > 5000:
        _last.clear()
    if now - _last.get(pid, -1e9) < config.RATE_SECONDS:
        return True
    _last[pid] = now
    return False


@router.message(Command("start"))
async def start(m: Message):
    await game.join(m.from_user.id, m.from_user.first_name)
    await m.answer(
        "You arrive on a small river boat with 20 coins, a cloth bag, and a letter:\n"
        "'Find out what happened to the Meenakshi. Do not trust the Company ledger.'\n\n"
        "/time /map\n/explore salt_bazaar | docks | lighthouse\n/talk meera (then just type, /bye to leave)\n/shop /buy /sell\n/status /inventory /rumors /refill")


@router.message(Command("time"))
async def clock(m: Message):  # free
    c = season.now()
    meta = await db.one("SELECT * FROM world_meta WHERE world_id=%s", (W,))
    items, _ = await game.catalog()
    prices = "\n".join(f"  {i['name']}: {i['price']}" for i in items.values() if i["base_price"])
    await m.answer(f"Season {c['season']}, Day {c['day']} of 30: {c['phase']}\n{c['hint']}\n"
                   f"Tide: {meta['tide']}. Weather: {meta['weather']}.\n\nPrices (coins):\n{prices}\n\n"
                   "A new day begins at 00:00 UTC.")


@router.message(Command("shop"))
async def shop(m: Message):  # free: no energy, no LLM
    await m.answer(await trade.shop(m.from_user.id))


@router.message(Command("buy", "sell"))
async def deal(m: Message, command: CommandObject):
    words = (command.args or "").lower().split()
    qty = 1
    if words and words[-1].isdigit():
        qty = int(words.pop())
    if not words:
        return await m.answer(f"Use: /{command.command} rope 2. See /shop.")
    await m.answer(await trade.propose(m.from_user.id, command.command, [(" ".join(words), qty)]))


@router.message(Command("pay"))
async def pay(m: Message):
    await m.answer(await game.pay(m.from_user.id))


@router.message(Command("quest"))
async def quest(m: Message):  # free; travelling there costs actions
    if limited(m.from_user.id):
        return await m.answer("Slow down, the mud is deep.")
    await m.answer(await quests.advance(m.from_user.id))


@router.message(Command("map"))
async def town_map(m: Message):  # free: no energy, no LLM
    p = await game.player(m.from_user.id)
    if not p:
        return await m.answer("Send /start first.")
    _, locs = await game.catalog()
    npcs = await db.rows("SELECT npc_id,name,location_id FROM npcs WHERE world_id=%s ORDER BY name", (W,))
    blocks = []
    for key, loc in locs.items():
        here = " (you are here)" if key == p["location_id"] else ""
        who = [f"  {n['name']}: /talk {n['npc_id']}" for n in npcs if n["location_id"] == key]
        blocks.append("\n".join([f"{loc['name']}{here}", f"  /explore {key}", *(who or ["  No one around."])]))
    await m.answer("Map of Neelbandar\n\n" + "\n\n".join(blocks))


@router.message(Command("explore"))
async def explore(m: Message, command: CommandObject):
    pid = m.from_user.id
    p = await game.player(pid)
    if not p:
        return await m.answer("Send /start first.")
    if limited(pid):
        return await m.answer("Slow down, the mud is deep.")
    _, locs = await game.catalog()
    target = (command.args or p["location_id"]).strip().lower()
    if target not in locs:
        return await m.answer("Places: " + ", ".join(locs))
    if target != p["location_id"]:  # looking around where you stand is free
        if not await energy.spend(pid):
            return await m.answer("You are tired. Come back tomorrow, or /refill.")
        await game.move(pid, target)
        _chats.pop(pid, None)  # walking away ends the conversation
    meta = await db.one("SELECT * FROM world_meta WHERE world_id=%s", (W,))
    npcs = await db.rows("SELECT npc_id,name FROM npcs WHERE world_id=%s AND location_id=%s", (W, target))
    who = ", ".join(f"{n['name']} (/talk {n['npc_id']})" for n in npcs) or "no one"
    await m.answer(f"{locs[target]['name']}\n{locs[target]['description']}\n"
                   f"Day {season.now()['day']}. Tide: {meta['tide']}. Weather: {meta['weather']}.\nHere: {who}")


async def say(m: Message, npc_id, said):
    pid = m.from_user.id
    if limited(pid):
        return await m.answer("Slow down, let them finish their tea.")
    p = await game.player(pid)
    npc = await db.one("SELECT name,location_id FROM npcs WHERE world_id=%s AND npc_id=%s", (W, npc_id))
    present = bool(p and npc and npc["location_id"] == p["location_id"])
    starting = present and chatting_with(pid) != npc_id
    if present:
        _chats[pid] = (npc_id, time.monotonic())
    elif chatting_with(pid) == npc_id:  # they have moved on
        _chats.pop(pid, None)
    reply = await game.talk(pid, npc_id, said)  # explains absent or unknown names for free
    if starting:
        reply += f"\n\nYou are talking with {npc['name']}. Just type to reply. /bye to leave."
    await m.answer(reply)


@router.message(Command("talk"))
async def talk(m: Message, command: CommandObject):
    parts = (command.args or "").split(maxsplit=1)
    if not parts:
        return await m.answer("Use: /talk meera")
    await say(m, parts[0].lower(), parts[1] if len(parts) > 1 else "Hello.")


@router.message(Command("bye"))
async def bye(m: Message):
    if _chats.pop(m.from_user.id, None):
        return await m.answer("You take your leave.")
    await m.answer("You are not talking with anyone.")


@router.message(Command("update"), F.from_user.id == config.ADMIN_ID)
async def self_update(m: Message):  # takes no arguments: only pulls the configured repo
    if _update_lock.locked():
        return await m.answer("An update is already running.")
    async with _update_lock:
        await m.answer("Checking for updates...")
        try:
            changed, text = await asyncio.to_thread(updater.update)
        except Exception:
            logging.exception("update failed")
            return await m.answer("Update failed. See the server log.")
        if not changed:
            return await m.answer(text)
        if not updater.supervised():
            return await m.answer(text + "\nRestart the app by hand (use run.bat or run.sh for auto restart).")
        await m.answer(text + "\nRestarting...")
        updater.restart(m.chat.id)


# plain text (not a command) goes to whoever you are talking with
@router.message(F.text, ~F.text.startswith("/"))
async def chat(m: Message):
    word = m.text.strip().lower().rstrip(".!")
    if trade.waiting(m.from_user.id):
        if word in ("yes", "y", "pay", "deal"):
            return await m.answer(await game.pay(m.from_user.id))
        if word in ("no", "n"):
            trade.drop(m.from_user.id)
            return await m.answer("Deal cancelled.")
    npc_id = chatting_with(m.from_user.id)
    if not npc_id:
        return await m.answer("You are not talking with anyone. See /map, then /talk <name>.")
    await say(m, npc_id, m.text)


@router.message(Command("status", "inventory"))
async def status(m: Message):
    pid = m.from_user.id
    p = await game.player(pid)
    if not p:
        return await m.answer("Send /start first.")
    free, paid = await energy.left(pid)
    inv = await db.rows("SELECT item_id,qty FROM inventories WHERE world_id=%s AND player_id=%s AND qty>0", (W, pid))
    rep = await db.rows("SELECT npc_id,score FROM reputation WHERE world_id=%s AND player_id=%s", (W, pid))
    actions = "unlimited (GM)" if energy.is_gm(pid) else f"{free} free, {paid} paid"
    made = await stall.names()
    bag = ", ".join(f"{made.get(i['item_id'], i['item_id'])} x{i['qty']}" for i in inv) or "empty"
    reps = ", ".join(f"{r['npc_id']} {r['score']}" for r in rep) or "stranger"
    await m.answer(f"Coins: {p['coins']}\nActions: {actions}\n"
                   f"Place: {p['location_id']}\nBag: {bag}\nReputation: {reps}")


@router.message(Command("rumors"))
async def rumors(m: Message):
    # town feed, shared by all players
    r = await db.rows("SELECT summary FROM world_events WHERE world_id=%s ORDER BY id DESC LIMIT 5", (W,))
    await m.answer("\n".join(f"• {x['summary']}" for x in r) or "The town is quiet.")


@router.message(Command("refill"))
async def refill(m: Message, bot: Bot):
    if not config.SUPPORT_CONTACT:
        return await m.answer("Refills are not open yet.")
    if not await game.player(m.from_user.id):
        return await m.answer("Send /start first.")
    await bot.send_invoice(
        chat_id=m.chat.id, title="Energy refill", description=f"+{config.REFILL_ACTIONS} actions",
        payload=config.REFILL_PAYLOAD, provider_token="", currency="XTR",
        prices=[LabeledPrice(label="Refill", amount=config.REFILL_STARS)])


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = (q.invoice_payload == config.REFILL_PAYLOAD and q.currency == "XTR"
          and q.total_amount == config.REFILL_STARS and await game.player(q.from_user.id) is not None)
    await q.answer(ok=ok, error_message=None if ok else "This invoice is no longer valid.")


@router.message(F.successful_payment)
async def paid(m: Message):
    s = m.successful_payment
    if s.invoice_payload != config.REFILL_PAYLOAD or s.currency != "XTR":
        return
    new = await energy.credit_purchase(
        m.from_user.id, s.telegram_payment_charge_id, s.invoice_payload, s.total_amount)
    if new:
        await m.answer(f"+{config.REFILL_ACTIONS} actions. The kettle is on.")


@router.message(Command("paysupport"))
async def paysupport(m: Message):
    if not config.SUPPORT_CONTACT:
        return await m.answer("Refills are not open yet.")
    await m.answer(f"Payment problem? Contact {config.SUPPORT_CONTACT} with the date of purchase.")


async def set_commands(bot: Bot):
    commands = [("start", "Arrive in Neelbandar"), ("time", "Day, season, tide and prices"), ("map", "Places and who is there"), ("explore", "Visit a place: /explore docks"),
                ("talk", "Start a conversation: /talk meera"), ("bye", "End the conversation"), ("status", "Coins, actions, reputation"),
                ("inventory", "Check your bag"), ("rumors", "Latest town rumors"), ("quest", "Your errand"),
                ("shop", "Goods and prices here"), ("buy", "Buy: /buy rope 2"),
                ("sell", "Sell: /sell fish 1"), ("pay", "Confirm a waiting deal"),
                ("createnpc", "Create your own character"), ("cancel", "Cancel character creation")]
    if config.SUPPORT_CONTACT:  # payments are open only with a support contact
        commands += [("refill", "Buy more actions"), ("paysupport", "Help with a payment")]
    menu = [BotCommand(command=c, description=d) for c, d in commands]
    await bot.set_my_commands(menu)
    if config.ADMIN_ID:  # only the GM's chat shows the GM commands
        extra = [BotCommand(command=c, description=d) for c, d in gm.COMMANDS]
        await bot.set_my_commands(menu + extra, scope=BotCommandScopeChat(chat_id=config.ADMIN_ID))


async def announce_update(bot: Bot):
    notice = updater.take_notice()
    if notice:
        await bot.send_message(notice[0], f"Update finished. Back online on version {notice[1]}.")


def build():
    bot, dp = Bot(config.BOT_TOKEN), Dispatcher()
    dp.include_router(gm.router)
    dp.include_router(custom.gm_router)
    dp.include_router(custom.router)  # before the chat handler and the refill payment handlers
    dp.include_router(router)
    return bot, dp
