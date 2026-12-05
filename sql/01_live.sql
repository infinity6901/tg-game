CREATE DATABASE IF NOT EXISTS neel_live CHARACTER SET utf8mb4;
USE neel_live;

CREATE TABLE IF NOT EXISTS players (
  world_id INT NOT NULL DEFAULT 1, player_id BIGINT NOT NULL,
  name VARCHAR(64) NOT NULL, location_id VARCHAR(32) NOT NULL DEFAULT 'salt_bazaar',
  coins INT NOT NULL DEFAULT 20, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (world_id, player_id)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS locations (
  world_id INT NOT NULL, location_id VARCHAR(32) NOT NULL, name VARCHAR(64) NOT NULL,
  description VARCHAR(300) NOT NULL, PRIMARY KEY (world_id, location_id)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS npcs (
  world_id INT NOT NULL, npc_id VARCHAR(32) NOT NULL, name VARCHAR(64) NOT NULL,
  location_id VARCHAR(32) NOT NULL, personality VARCHAR(500) NOT NULL,
  public_goal VARCHAR(200) NOT NULL, secret VARCHAR(400) NOT NULL,
  is_custom TINYINT NOT NULL DEFAULT 0, creator_user_id BIGINT NULL,
  last_updated_at DATETIME NOT NULL DEFAULT '2000-01-01',
  PRIMARY KEY (world_id, npc_id), KEY (world_id, last_updated_at)) ENGINE=InnoDB;

-- item catalog: needed to validate item_change
CREATE TABLE IF NOT EXISTS items (
  world_id INT NOT NULL, item_id VARCHAR(32) NOT NULL, name VARCHAR(64) NOT NULL,
  base_price INT NOT NULL, price INT NOT NULL,
  found_at VARCHAR(32) NULL, -- only here may the LLM grant it; NULL = never
  PRIMARY KEY (world_id, item_id)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inventories (
  world_id INT NOT NULL, player_id BIGINT NOT NULL, item_id VARCHAR(32) NOT NULL,
  qty INT NOT NULL DEFAULT 0, PRIMARY KEY (world_id, player_id, item_id)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reputation (
  world_id INT NOT NULL, player_id BIGINT NOT NULL, npc_id VARCHAR(32) NOT NULL,
  score INT NOT NULL DEFAULT 0, PRIMARY KEY (world_id, player_id, npc_id)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS world_events (
  id BIGINT AUTO_INCREMENT PRIMARY KEY, world_id INT NOT NULL, npc_id VARCHAR(32) NOT NULL,
  action_type VARCHAR(20) NOT NULL, location_id VARCHAR(32) NOT NULL,
  summary VARCHAR(140) NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  KEY (world_id, id)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS summaries (
  world_id INT NOT NULL, kind ENUM('npc','location') NOT NULL, ref_id VARCHAR(32) NOT NULL,
  summary TEXT NOT NULL, last_5_events JSON NOT NULL,
  PRIMARY KEY (world_id, kind, ref_id)) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS world_meta (
  world_id INT PRIMARY KEY, last_tick_at DATETIME NULL,
  tide VARCHAR(10) NOT NULL DEFAULT 'high', weather VARCHAR(12) NOT NULL DEFAULT 'light rain'
) ENGINE=InnoDB;
