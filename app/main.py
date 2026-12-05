import asyncio
import hmac
import logging
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request

from . import bot as botmod, config, db, game, llm, ticker

logging.basicConfig(level=logging.INFO)
bot, dp = botmod.build()
seen, tasks = {}, set()


def start_timer():
    if config.TICK_MINUTES <= 0:
        return None
    minutes = max(config.TICK_MINUTES, config.TICK_MIN_GAP_MIN)
    logging.info("built-in ticker: every %s minutes", minutes)
    return subprocess.Popen(
        [sys.executable, "-m", "app.tick_timer", str(minutes), str(config.APP_PORT)],
        stdin=subprocess.PIPE, cwd=Path(__file__).resolve().parent.parent)


@asynccontextmanager
async def lifespan(app):
    await db.start()
    if config.PUBLIC_URL:
        await bot.set_webhook(config.PUBLIC_URL + "/telegram/webhook",
                              secret_token=config.WEBHOOK_SECRET,
                              allowed_updates=["message", "pre_checkout_query"])
    try:
        await botmod.set_commands(bot)
    except Exception:  # a missing menu must not stop the game
        logging.exception("could not set bot commands")
    try:
        await botmod.announce_update(bot)
    except Exception:
        logging.exception("could not announce the update")
    timer = start_timer()
    yield
    if timer:
        timer.terminate()
        timer.wait(timeout=10)
    for group in (tasks, game._tasks):  # let replies in progress finish
        if group:
            await asyncio.wait(set(group), timeout=30)
    await llm.close()
    await bot.session.close()
    await db.stop()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def check(given, expected):
    if not hmac.compare_digest((given or "").encode(), expected.encode()):
        raise HTTPException(403)


@app.post("/telegram/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(None)):
    check(x_telegram_bot_api_secret_token, config.WEBHOOK_SECRET)
    update = Update.model_validate(await request.json(), context={"bot": bot})
    if update.message and update.message.successful_payment:
        # Wait for payments: an error returns 500, so Telegram retries and no credit is lost.
        await dp.feed_update(bot, update)
        return {"ok": True}
    if update.update_id not in seen:  # drop redeliveries
        seen[update.update_id] = None
        if len(seen) > 1000:
            del seen[next(iter(seen))]
        task = asyncio.create_task(handle(update))
        tasks.add(task)
        task.add_done_callback(tasks.discard)
    return {"ok": True}  # answer Telegram at once; the reply is sent when ready


async def handle(update):
    try:
        await dp.feed_update(bot, update)
    except Exception:
        logging.exception("update failed")


@app.post("/internal/tick")
async def tick(x_tick_secret: str = Header(None)):
    check(x_tick_secret, config.TICK_SECRET)
    return await ticker.run_tick()
