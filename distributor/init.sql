CREATE TABLE IF NOT EXISTS transactions (
    transaction_id VARCHAR(255) PRIMARY KEY,
    pump_id INT,
    fuel_type VARCHAR(10),
    liters DECIMAL(10, 2),
    price_per_liter DECIMAL(10, 2),
    sent_to_central TINYINT(1) DEFAULT 0,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS config (
    config_key VARCHAR(255) PRIMARY KEY,
    config_value VARCHAR(255) NOT NULL
);

INSERT INTO config (config_key, config_value) VALUES ('profit_margin', '0.0') ON DUPLICATE KEY UPDATE config_key=config_key;
INSERT INTO config (config_key, config_value) VALUES ('distributor_id', '0') ON DUPLICATE KEY UPDATE config_key=config_key;
