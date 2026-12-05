-- v1.1 timeline correction for an existing database. Run once as root. Safe to run again.
USE neel_live;
UPDATE npcs SET secret='Her mother was the runner who delivered the letter that made the Company leave, and died 8 years ago without telling the full truth. Meera was not born then. She inherited the guilt and a small wooden box with one unsent copy, and fears the Company will return.'
 WHERE world_id=1 AND npc_id='meera';
UPDATE npcs SET secret='His father captained the Meenakshi and died in the wreck. Rafi was 2, asleep at home. The town blamed his father. Rafi inherited his compass, debts and reputation, and wants to clear his name.'
 WHERE world_id=1 AND npc_id='rafi';
UPDATE npcs SET secret='Her father, a Company clerk aged 20 when it left and now 70, was paid to stay silent. She was born long after. She found his payment ledger and hid it.'
 WHERE world_id=1 AND npc_id='inaya';
UPDATE npcs SET secret='On duty at 21 the night the Company left, he saw a small boat leave the warehouse. He wrote it in his log, then tore the page out to protect someone.'
 WHERE world_id=1 AND npc_id='das';
-- drop memory and rumors written under the old lore
UPDATE summaries s JOIN npcs n ON n.world_id=s.world_id AND n.npc_id=s.ref_id
 SET s.summary=CONCAT(n.name,' wants to: ',n.public_goal,' Nothing unusual has happened yet.'), s.last_5_events='[]'
 WHERE s.world_id=1 AND s.kind='npc' AND n.npc_id IN ('meera','rafi');
DELETE FROM world_events WHERE world_id=1 AND npc_id IN ('meera','rafi');
DELETE FROM neel_ledger.energy_transactions WHERE world_id=1 AND reason IN ('told:meera','told:rafi');
