-- custom NPC submissions. Run once as root. Safe to run again.
USE neel_live;
CREATE TABLE IF NOT EXISTS npc_submissions (
  id INT AUTO_INCREMENT PRIMARY KEY, world_id INT NOT NULL, creator_user_id BIGINT NOT NULL,
  status VARCHAR(10) NOT NULL DEFAULT 'draft', -- draft, pending, approved, rejecting, rejected
  npc_id VARCHAR(32) NOT NULL, name VARCHAR(64) NOT NULL, age INT NOT NULL,
  location_id VARCHAR(32) NOT NULL, personality VARCHAR(200) NOT NULL,
  backstory VARCHAR(250) NOT NULL, public_goal VARCHAR(200) NOT NULL, secret VARCHAR(400) NOT NULL,
  charge_id VARCHAR(191) NULL, stars INT NOT NULL DEFAULT 0,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, KEY (world_id, status)) ENGINE=InnoDB;
