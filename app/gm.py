"""GM mode: commands only the ADMIN_ID account can use."""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from . import config, db, game, season, standing, ticker

W = config.WORLD_ID
router = Router()
router.message.filter(F.chat.type == "private", F.from_user.id == config.ADMIN_ID)

COMMANDS = [("gm", "GM help"), ("setcoins", "Set your coins: /setcoins 100"),
            ("setrep", "Set reputation: /setrep meera 10"), ("tick", "Run the world ticker now"),
            ("setday", "Jump to a season day: /setday 21"),
            ("update", "Update the bot from the repo")]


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


@router.message(Command("tick"))
async def tick(m: Message):
    await m.answer("Moving the world...")
    result = await ticker.run_tick(force=True)
    if result["status"] != "ok":
        return await m.answer(f"Tick {result['status']}.")
    await m.answer(f"Tick done: {result['events']} new event(s). See /rumors and /map.")
