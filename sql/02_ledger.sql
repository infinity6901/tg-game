CREATE DATABASE IF NOT EXISTS neel_ledger CHARACTER SET utf8mb4;
USE neel_ledger;

CREATE TABLE IF NOT EXISTS payment_receipts (
  telegram_payment_charge_id VARCHAR(191) PRIMARY KEY, world_id INT NOT NULL,
  player_id BIGINT NOT NULL, payload VARCHAR(64) NOT NULL, stars INT NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB;

-- one row per player per UTC day; paid = purchased actions, carried forward until used
CREATE TABLE IF NOT EXISTS daily_action_counters (
  world_id INT NOT NULL, player_id BIGINT NOT NULL, day DATE NOT NULL,
  used INT NOT NULL DEFAULT 0, paid INT NOT NULL DEFAULT 0,
  PRIMARY KEY (world_id, player_id, day)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS energy_transactions (
  id BIGINT AUTO_INCREMENT PRIMARY KEY, world_id INT NOT NULL, player_id BIGINT NOT NULL,
  delta INT NOT NULL, reason VARCHAR(32) NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, KEY (world_id, player_id)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS archived_story_summaries (
  id BIGINT AUTO_INCREMENT PRIMARY KEY, world_id INT NOT NULL, source_id BIGINT NOT NULL,
  summary VARCHAR(140) NOT NULL, happened_at TIMESTAMP NOT NULL,
  UNIQUE KEY (world_id, source_id)) ENGINE=InnoDB;
