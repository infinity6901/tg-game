-- v1.3: letter chain, Rafi's public history, Arc 1 quest item. Run once as root. Safe to run again.
USE neel_live;
UPDATE npcs SET secret='A Company clerk wrote the old letter that made the Company leave; her mother was the runner who delivered it, and died 8 years ago. Meera did not write, send or deliver it. She keeps her mother''s handwritten copy, carries the guilt, and fears the Company will return. The new letter that brought the player here is her own.'
 WHERE world_id=1 AND npc_id='meera';
UPDATE npcs SET personality='Retired smuggler, 52. Loud, charming, sea metaphors. Everyone knows his father went down with the Meenakshi when Rafi was two, and he says so when the wreck comes up.',
 secret='The town blamed his father, the Meenakshi''s captain, for smuggling and for the wreck. Rafi inherited the compass, the debts and the bad name, and wants to clear it.'
 WHERE world_id=1 AND npc_id='rafi';
UPDATE npcs SET secret='Her father, a Company clerk aged 20 when it left and now 70, was paid to stay silent. He is not the clerk who wrote the old letter. She was born long after, found his payment ledger and hid it.'
 WHERE world_id=1 AND npc_id='inaya';
INSERT IGNORE INTO items VALUES (1,'sugar','Missing sugar sack',0,0,NULL);
