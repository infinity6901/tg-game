USE neel_live;
INSERT IGNORE INTO world_meta (world_id) VALUES (1);
INSERT IGNORE INTO locations VALUES
(1,'salt_bazaar','Salt Bazaar','Covered market, tin roof leaking, everyone shouting prices.'),
(1,'docks','The Docks','Muddy wooden piers, nets, gulls, tar. The locked warehouse sits at the far end.'),
(1,'lighthouse','The Lighthouse','Stone tower on the cliff, 80 steps up. The lamp still burns.');
INSERT IGNORE INTO npcs (world_id,npc_id,name,location_id,personality,public_goal,secret) VALUES
(1,'meera','Meera','salt_bazaar','Tea stall owner, 34. Warm, sharp, funny. Offers tea first, calls everyone beta.','Keep the bazaar independent and prices fair.','A Company clerk wrote the old letter that made the Company leave; her mother was the runner who delivered it, and died 8 years ago. Meera did not write, send or deliver it. She keeps her mother''s handwritten copy, carries the guilt, and fears the Company will return. The new letter that brought the player here is her own.'),
(1,'rafi','Captain Rafi','docks','Retired smuggler, 52. Loud, charming, sea metaphors. Everyone knows his father went down with the Meenakshi when Rafi was two, and he says so when the wreck comes up.','Reopen the old northern trade route.','The town blamed his father, the Meenakshi''s captain, for smuggling and for the wreck. Rafi inherited the compass, the debts and the bad name, and wants to clear it.'),
(1,'inaya','Guard Inaya','docks','Town guard, 28. Strict, fair, tired. Short direct sentences.','Keep curfew, stop smuggling, protect the warehouse.','Her father, a Company clerk aged 20 when it left and now 70, was paid to stay silent. He is not the clerk who wrote the old letter. She was born long after, found his payment ledger and hid it.'),
(1,'das','Keeper Das','lighthouse','Lighthouse keeper, 71. Quiet, poetic, speaks of light and weather, at most 2 sentences.','Keep the lamp lit and watch the wreck.','On duty at 21 the night the Company left, he saw a small boat leave the warehouse. He wrote it in his log, then tore the page out to protect someone.');
INSERT IGNORE INTO items VALUES
(1,'salt','Salt (1 bag)',8,8,NULL),(1,'fish','Fish (1 basket)',6,6,'docks'),
(1,'tea','Tea (1 cup)',1,1,'salt_bazaar'),(1,'lamp_oil','Lamp Oil',12,12,NULL),
(1,'rope','Rope',5,5,NULL),(1,'company_coin','Company Coin',50,50,NULL),
(1,'sugar','Missing sugar sack',0,0,NULL);
INSERT IGNORE INTO summaries
SELECT world_id,'npc',npc_id,CONCAT(name,' wants to: ',public_goal,' Nothing unusual has happened yet.'),'[]' FROM npcs;
INSERT IGNORE INTO summaries
SELECT world_id,'location',location_id,description,'[]' FROM locations;
