# Port of Neelbandar (MVP)

## Setup
1. MySQL `my.cnf`, under `[mysqld]`: `innodb_buffer_pool_size = 128M` (do not skip). Restart MySQL.
2. As MySQL root:
   `mysql < sql/01_live.sql && mysql < sql/02_ledger.sql && mysql < sql/03_seed.sql`

       CREATE USER 'neel'@'127.0.0.1' IDENTIFIED BY 'your-password';
       GRANT SELECT,INSERT,UPDATE,DELETE ON neel_live.* TO 'neel'@'127.0.0.1';
       GRANT SELECT,INSERT,UPDATE ON neel_ledger.* TO 'neel'@'127.0.0.1';

3. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
4. `cp .env.example .env`, fill it in (including `SUPPORT_CONTACT`), `chmod 600 .env`. The app loads it itself.
5. Run exactly ONE worker, behind an HTTPS reverse proxy (Telegram webhooks need HTTPS):
   `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1`
6. Cron, every 30 minutes:
   `*/30 * * * * curl -fsS -m 120 -X POST -H "X-Tick-Secret: YOUR_SECRET" http://127.0.0.1:8000/internal/tick`
   Block `/internal/` in the reverse proxy.

## Run with self-update
Clone the repo, do the setup above inside the clone, then start with `run.bat` (Windows) or `./run.sh`
instead of calling uvicorn. Set `ADMIN_ID` in `.env`. Send `/update` to the bot: it fast-forwards from
the repo, installs changed requirements, checks that the app imports (otherwise rolls back) and restarts.
SQL changes are never applied automatically. Anyone who can push to this repo can run code on your machine.
Use one supervisor only: with systemd, let it start `run.sh`.

## GM mode
The `ADMIN_ID` account has unlimited actions and no cooldown, plus `/gm`, `/setcoins`, `/setrep`,
`/tick` and `/update`. The GM plays in the live world: talks and ticks affect shared rumors and memory.

## Timer and monsoon clock
On Windows the app starts a small side process that ticks every 30 minutes (`TICK_MINUTES`, `APP_PORT`).
On a server keep using cron. One UTC day is one game day; a season is 30 days from `SEASON_START`.
`/time` shows day, phase, tide, weather and prices. GM `/setday` is temporary and affects everyone.
Not built: scripted Big Storm events and the new rumor seed at season reset.

## Reputation
Talking gives at most +1 per NPC per UTC day (never for a plain greeting); a message costs at most -2. At -5 the NPC refuses for 24 hours, then resets to -4.

## Lore v1.1
Existing database: run `sql/04_lore_v11.sql` once as root. Timeline claims are checked by pattern
(`app/lore.py`) in dialogue, rumors, ticker events and memory; unusual wording can slip through.
Secrets stay out of the shared system prompt so they are not exposed below reputation 10.

## Resets and custom characters
GM `/resetme` and `/resetworld` need a second `... confirm` message. Ledger history is never deleted.
Custom characters: run `sql/05_custom_npc.sql` once as root. Players use `/createnpc` (needs `ADMIN_ID`
and `SUPPORT_CONTACT`), pay `CUSTOM_NPC_STARS`, and the GM uses `/pending`, `/approve`, `/reject`
(refunds). The GM creates for free and without review.

## Lore v1.3 and Arc 1 errands
Existing database: run `sql/06_lore_v13.sql` once as root. `/quest` runs two errands for Meera
(+2 each, outside the daily talk limit). With one talk gain a day that reaches 10 within 7 days.
Raju's rumor, trust quests for others and an Arc 1 ending scene are not built.

## Test Stars
Use Telegram's test environment (separate bot token; the Bot API server must be pointed at test mode),
or buy once for real and refund with `refundStarPayment`. This code uses the production API by default.

## Choices made where the spec was open or conflicting
- Added tables `items` and `world_meta` (in the live schema). No new services.
- Reputation: clamped to -5..+5 as specified, then gains capped at +1 per talk (`MAX_REP_GAIN`).
- NPC secrets are only sent to the model at reputation 10+.
- The LLM can only give or take items whose `found_at` is the player's location; max one given.
- Paid actions carry over between days. Paid turns use the smart model.
- Failed turns refund the action. Stars price: 25.

## Not built yet
/trade, /investigate, trust quests, mystery arcs, reputation -10
bad rumor,
Supporter Pass, private realms (WORLD_ID is fixed at 1), Mini App.

## Limits
The lore and rumor filters are word-based heuristics; they will not catch every invention.

## Trading
`/shop` lists goods here, `/buy rope 2`, `/sell fish 1`, then reply `yes` or `/pay`. NPCs can propose a deal in chat; only the game moves coins and goods. The single currency is coins. Traders pay 80% of the price. Tea cannot be resold.

## Stalls
Run `sql/07_stalls.sql` once as root. `/createnpc` asks what the character sells (up to 3, `name, price, item or service`, 1 to 100 coins). Invented goods cannot be resold, characters under 18 cannot sell services, and coins paid go to no player. GM: `/setstall`, `/setitem`, `/setplace`, `/setnpc`, `/setprice`, `/settide`, `/setweather`.
