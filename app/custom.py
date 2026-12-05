"""Custom characters: guided form, Stars payment, GM review, then live in the shared world."""
import logging
import re

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import LabeledPrice, Message, PreCheckoutQuery

from . import config, db, game, lore, stall
from .schemas import BANNED

W = config.WORLD_ID
router = Router()
router.message.filter(F.chat.type == "private")
log = logging.getLogger("custom")
PREFIX = "custom_npc:"
RESERVED = {"meera", "rafi", "inaya", "das", "hana", "raju", "kalu", "leela", "moti", "stranger"}
STEPS = [  # field, question, max length
    ("name", "Character's name? (letters and spaces)", 24),
    ("age", "Their age? (13 to 100)", 3),
    ("location_id", "Where do they stay? salt_bazaar, docks or lighthouse", 32),
    ("personality", "How do they behave and speak?", 200),
    ("backstory", "Their backstory?", 250),
    ("public_goal", "A goal everyone knows?", 200),
    ("secret", "A secret, shared only with trusted players?", 400),
    ("stall", "What do they sell? Up to 3, one per line:\nname, price, item or service\n"
              "Example:\nNeck massage, 5, service\nShell charm, 3, item\nOr send none.", 200),
]
_forms = {}  # player_id -> dict of answers; in memory, a restart clears it


def slug(name):
    return re.sub(r"[^a-z]", "", name.lower())[:20]


def check(field, value, limit, data):
    """Returns (clean value, None) or (None, problem)."""
    if field == "stall":
        if len(value) > limit:
            return None, f"Please keep it under {limit} characters."
        return stall.parse(value, data["age"])
    value = " ".join(value.split())
    if not value or len(value) > limit:
        return None, f"Please keep it between 1 and {limit} characters."
    if BANNED.search(value):
        return None, "That breaks the lore: no modern technology or real magic."
    if field == "name":
        if not re.fullmatch(r"[A-Za-z][A-Za-z ]+", value) or slug(value) in RESERVED:
            return None, "Use a new name made of letters and spaces."
    if field == "age":
        if not value.isdigit() or not 13 <= int(value) <= 100:
            return None, "Send a number from 13 to 100."
        value = int(value)
    if field == "location_id":
        value = value.lower().replace(" ", "_")
        if value not in ("salt_bazaar", "docks", "lighthouse"):
            return None, "Choose salt_bazaar, docks or lighthouse."
    if field in ("personality", "backstory", "public_goal", "secret"):
        if lore.claims_past(value, data["age"], data["name"]):
            return None, ("The Company left 50 years ago. At this age they could not have lived it "
                          "that way. Make it a story inherited from a parent.")
    return value, None


@router.message(Command("createnpc"))
async def create(m: Message):
    pid = m.from_user.id
    if not await game.player(pid):
        return await m.answer("Send /start first.")
    if pid != config.ADMIN_ID and not (config.ADMIN_ID and config.SUPPORT_CONTACT):
        return await m.answer("Custom characters are not open yet.")
    try:
        await db.one("SELECT 1 FROM npc_submissions LIMIT 1")
        await db.one("SELECT 1 FROM npc_stall_requests LIMIT 1")
    except Exception:
        log.exception("run sql/05_custom_npc.sql and sql/07_stalls.sql")
        return await m.answer("Custom characters are not set up yet.")
    _forms[pid] = {}
    fee = "free for the GM" if pid == config.ADMIN_ID else f"{config.CUSTOM_NPC_STARS} Stars, after review of your answers"
    await m.answer(f"Create a character ({fee}).\nIt becomes PUBLIC: every player can meet it. "
                   "The GM reviews it first. /cancel to stop.\n\n" + STEPS[0][1])


@router.message(Command("cancel"))
async def cancel(m: Message):
    await m.answer("Cancelled." if _forms.pop(m.from_user.id, None) is not None else "Nothing to cancel.")


@router.message(F.text, ~F.text.startswith("/"), lambda m: m.from_user.id in _forms)
async def answer(m: Message, bot: Bot):
    pid = m.from_user.id
    data = _forms[pid]
    if len(data) == len(STEPS):
        if m.text.strip().lower() != "yes":
            return await m.answer("Send yes to submit, or /cancel.")
        return await submit(m, bot, _forms.pop(pid))
    field, _, limit = STEPS[len(data)]
    value, problem = check(field, m.text, limit, data)
    if problem:
        return await m.answer(problem)
    data[field] = value
    if len(data) < len(STEPS):
        return await m.answer(STEPS[len(data)][1])
    await m.answer("\n".join(f"{k}: {stall.show(v) if k == 'stall' else v}" for k, v in data.items()) +
                   "\n\nThis cannot be edited later. Send yes to submit, or /cancel.")


async def submit(m: Message, bot: Bot, d):
    pid = m.from_user.id
    if await db.one("SELECT 1 FROM npcs WHERE world_id=%s AND npc_id=%s", (W, slug(d["name"]))):
        return await m.answer("That name is taken. Start again with /createnpc.")
    gm = pid == config.ADMIN_ID
    async with db.tx() as cur:
        await cur.execute(
            "INSERT INTO npc_submissions (world_id,creator_user_id,status,npc_id,name,age,location_id,"
            "personality,backstory,public_goal,secret) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (W, pid, "pending" if gm else "draft", slug(d["name"]), d["name"], d["age"], d["location_id"],
             d["personality"], d["backstory"], d["public_goal"], d["secret"]))
        sid = cur.lastrowid
        await cur.execute("INSERT INTO npc_stall_requests VALUES (%s,%s,%s)", (W, sid, stall.show(d["stall"])))
    if gm:
        return await m.answer(await go_live(sid) or "Could not add the character.")
    await bot.send_invoice(
        chat_id=m.chat.id, title="Custom character", description=f"{d['name']} joins Neelbandar after review",
        payload=f"{PREFIX}{sid}", provider_token="", currency="XTR",
        prices=[LabeledPrice(label="Custom character", amount=config.CUSTOM_NPC_STARS)])


async def go_live(sid):
    """pending -> approved. Returns a message, or None if it cannot go live."""
    async with db.tx() as cur:
        await cur.execute("SELECT * FROM npc_submissions WHERE world_id=%s AND id=%s FOR UPDATE", (W, sid))
        s = await cur.fetchone()
        if not s or s["status"] != "pending":
            return None
        text = f"Age {s['age']}. {s['personality']} Backstory: {s['backstory']}"[:500]
        await cur.execute(
            "INSERT IGNORE INTO npcs (world_id,npc_id,name,location_id,personality,public_goal,secret,"
            "is_custom,creator_user_id) VALUES (%s,%s,%s,%s,%s,%s,%s,1,%s)",
            (W, s["npc_id"], s["name"], s["location_id"], text, s["public_goal"], s["secret"], s["creator_user_id"]))
        if cur.rowcount == 0:
            return None  # name taken meanwhile; reject it to refund
        await cur.execute("SELECT offers FROM npc_stall_requests WHERE world_id=%s AND submission_id=%s", (W, sid))
        wanted = await cur.fetchone()
        if wanted:
            await stall.save(cur, s["npc_id"], stall.parse(wanted["offers"], s["age"])[0] or [])
        await cur.execute("INSERT IGNORE INTO summaries VALUES (%s,'npc',%s,%s,'[]')",
                          (W, s["npc_id"], f"{s['name']} wants to: {s['public_goal']} Newly arrived."))
        await cur.execute("UPDATE npc_submissions SET status='approved' WHERE id=%s", (sid,))
    return f"{s['name']} now lives in Neelbandar. /talk {s['npc_id']}"


@router.pre_checkout_query(F.invoice_payload.startswith(PREFIX))
async def pre_checkout(q: PreCheckoutQuery):
    sid = q.invoice_payload.removeprefix(PREFIX)
    ok = (sid.isdigit() and q.currency == "XTR" and q.total_amount == config.CUSTOM_NPC_STARS
          and await db.one("SELECT 1 FROM npc_submissions WHERE world_id=%s AND id=%s AND "
                           "creator_user_id=%s AND status='draft'", (W, int(sid), q.from_user.id)) is not None)
    await q.answer(ok=ok, error_message=None if ok else "This invoice is no longer valid.")


async def tell(bot, chat_id, text):
    try:
        await bot.send_message(chat_id, text)
    except Exception:
        log.exception("could not send a notice")


@router.message(F.successful_payment.invoice_payload.startswith(PREFIX))
async def paid(m: Message, bot: Bot):
    pay = m.successful_payment
    sid, charge, pid = int(pay.invoice_payload.removeprefix(PREFIX)), pay.telegram_payment_charge_id, m.from_user.id
    async with db.tx() as cur:
        await cur.execute(
            "INSERT IGNORE INTO neel_ledger.payment_receipts (telegram_payment_charge_id,world_id,"
            "player_id,payload,stars) VALUES (%s,%s,%s,%s,%s)", (charge, W, pid, pay.invoice_payload, pay.total_amount))
        if cur.rowcount == 0:
            return  # already handled
        await cur.execute("UPDATE npc_submissions SET status='pending',charge_id=%s,stars=%s WHERE world_id=%s "
                          "AND id=%s AND creator_user_id=%s AND status='draft'", (charge, pay.total_amount, W, sid, pid))
        accepted = cur.rowcount == 1
    if not accepted:  # paid twice for the same draft
        await bot.refund_star_payment(user_id=pid, telegram_payment_charge_id=charge)
        return await tell(bot, pid, "That character was already submitted, so your Stars were refunded.")
    await tell(bot, pid, "Paid. Your character is waiting for review.")
    await tell(bot, config.ADMIN_ID, f"New character #{sid} to review. /pending")


# --- GM review ---
gm_router = Router()
gm_router.message.filter(F.chat.type == "private", F.from_user.id == config.ADMIN_ID)


@gm_router.message(Command("pending"))
async def pending(m: Message):
    rows = await db.rows("SELECT * FROM npc_submissions WHERE world_id=%s AND status='pending' ORDER BY id LIMIT 3", (W,))
    if not rows:
        return await m.answer("Nothing to review.")
    for s in rows:
        wanted = await db.one("SELECT offers FROM npc_stall_requests WHERE world_id=%s AND submission_id=%s",
                              (W, s["id"]))
        await m.answer(f"#{s['id']} {s['name']}, {s['age']}, {s['location_id']}\nBehaviour: {s['personality']}\n"
                       f"Backstory: {s['backstory']}\nGoal: {s['public_goal']}\nSecret: {s['secret']}\n"
                       f"Sells: {wanted['offers'] if wanted else 'none'}\n\n"
                       f"/approve {s['id']}   /reject {s['id']}")


@gm_router.message(Command("approve"))
async def approve(m: Message, command: CommandObject, bot: Bot):
    if not (command.args or "").isdigit():
        return await m.answer("Use: /approve 1")
    sid = int(command.args)
    text = await go_live(sid)
    if not text:
        return await m.answer("Not pending, or the name is taken (then /reject it to refund).")
    s = await db.one("SELECT creator_user_id FROM npc_submissions WHERE id=%s", (sid,))
    await m.answer(text)
    if s["creator_user_id"] != m.from_user.id:
        await tell(bot, s["creator_user_id"], "Approved! " + text)


@gm_router.message(Command("reject"))
async def reject(m: Message, command: CommandObject, bot: Bot):
    if not (command.args or "").isdigit():
        return await m.answer("Use: /reject 1")
    sid = int(command.args)
    async with db.tx() as cur:  # claim it first, so it cannot be approved while refunding
        await cur.execute("UPDATE npc_submissions SET status='rejecting' WHERE world_id=%s AND id=%s "
                          "AND status='pending'", (W, sid))
        if cur.rowcount == 0:
            return await m.answer("Not pending.")
    s = await db.one("SELECT * FROM npc_submissions WHERE id=%s", (sid,))
    status = "rejected"
    try:
        if s["charge_id"]:
            await bot.refund_star_payment(user_id=s["creator_user_id"], telegram_payment_charge_id=s["charge_id"])
    except Exception:
        log.exception("refund failed")
        status = "pending"
    async with db.tx() as cur:
        await cur.execute("UPDATE npc_submissions SET status=%s WHERE id=%s", (status, sid))
    if status == "pending":
        return await m.answer("Refund failed; it is still pending. Check the log.")
    await m.answer("Rejected" + (" and refunded." if s["charge_id"] else "."))
    if s["creator_user_id"] != m.from_user.id:
        await tell(bot, s["creator_user_id"], f"{s['name']} was not accepted. Your Stars were refunded.")
