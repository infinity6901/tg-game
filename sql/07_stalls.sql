-- stalls: invented goods and services sold by characters. Run once as root. Safe to run again.
USE neel_live;
CREATE TABLE IF NOT EXISTS npc_offers (
  world_id INT NOT NULL, item_id VARCHAR(32) NOT NULL, npc_id VARCHAR(32) NOT NULL,
  name VARCHAR(30) NOT NULL, price INT NOT NULL, kind VARCHAR(7) NOT NULL, -- item or service
  active TINYINT NOT NULL DEFAULT 1, -- retired rows stay so owned goods keep their names
  PRIMARY KEY (world_id, item_id), KEY (world_id, npc_id)) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS npc_stall_requests (
  world_id INT NOT NULL, submission_id INT NOT NULL, offers VARCHAR(300) NOT NULL,
  PRIMARY KEY (world_id, submission_id)) ENGINE=InnoDB;
