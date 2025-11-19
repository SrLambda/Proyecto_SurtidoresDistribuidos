CREATE TABLE IF NOT EXISTS prices (
    fuel_type VARCHAR(10) PRIMARY KEY,
    price DECIMAL(10, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id VARCHAR(255) PRIMARY KEY,
    distributor_id INT,
    pump_id INT,
    fuel_type VARCHAR(10),
    liters DECIMAL(10, 2),
    price_per_liter DECIMAL(10, 2),
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Seed initial prices if table is empty
INSERT INTO prices (fuel_type, price) VALUES ('93', 1.20), ('95', 1.50), ('97', 1.80), ('diesel', 1.00)
ON DUPLICATE KEY UPDATE fuel_type=fuel_type;
