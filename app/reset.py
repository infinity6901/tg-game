"""Testing resets. Billing history and paid actions are always kept (the app cannot delete ledger rows)."""
from . import config, db, energy, game, trade

W = config.WORLD_ID
HOME = {"meera": "salt_bazaar", "rafi": "docks", "inaya": "docks", "das": "lighthouse"}


async def _clear_ledger(cur, pid=None):
    who, args = ("", (W,)) if pid is None else (" AND player_id=%s", (W, pid))
    # retire refusal, daily-gain and confession markers by renaming them
    await cur.execute("UPDATE neel_ledger.energy_transactions SET reason='reset' "
                      "WHERE world_id=%s AND reason LIKE '%%:%%'" + who, args)
    await cur.execute("UPDATE neel_ledger.daily_action_counters SET used=0 WHERE world_id=%s AND day=%s"
                      + who, (W, energy.today(), *args[1:]))


async def player(pid):
    async with db.tx() as cur:
        for table in ("players", "reputation", "inventories"):
            await cur.execute(f"DELETE FROM {table} WHERE world_id=%s AND player_id=%s", (W, pid))
        await _clear_ledger(cur, pid)
    trade.drop(pid)
    for key in [k for k in game._history if k[0] == pid]:
        del game._history[key]


async def world():
    """Wipes players and story state. Approved custom characters stay."""
    async with db.tx() as cur:
        for table in ("players", "reputation", "inventories", "world_events"):
            await cur.execute(f"DELETE FROM {table} WHERE world_id=%s", (W,))
        await cur.execute("UPDATE summaries s JOIN npcs n ON n.world_id=s.world_id AND n.npc_id=s.ref_id "
                          "SET s.summary=CONCAT(n.name,' wants to: ',n.public_goal,' Nothing unusual has "
                          "happened yet.'), s.last_5_events='[]' WHERE s.world_id=%s AND s.kind='npc'", (W,))
        await cur.execute("UPDATE summaries s JOIN locations l ON l.world_id=s.world_id AND "
                          "l.location_id=s.ref_id SET s.summary=l.description, s.last_5_events='[]' "
                          "WHERE s.world_id=%s AND s.kind='location'", (W,))
        for npc_id, home in HOME.items():
            await cur.execute("UPDATE npcs SET location_id=%s WHERE world_id=%s AND npc_id=%s", (home, W, npc_id))
        await cur.execute("UPDATE npcs SET last_updated_at='2000-01-01' WHERE world_id=%s", (W,))
        await cur.execute("UPDATE items SET price=base_price WHERE world_id=%s", (W,))
        await cur.execute("UPDATE world_meta SET last_tick_at=NULL, tide='high', weather='light rain' "
                          "WHERE world_id=%s", (W,))
        await _clear_ledger(cur)
    game._history.clear()
    trade._offers.clear()
