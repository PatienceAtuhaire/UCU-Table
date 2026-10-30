-- ============================================================================
-- schema.sql : THE DATABASE DESIGN (single source of truth)
--
-- This file is plain standard SQL. The Python code (app/database.py) runs it
-- to create the tables, and database/generate_erd.py reads the resulting
-- tables to draw the ERD picture, so the diagram can never drift away from
-- the real design.
--
-- Conventions
--   * PK = primary key (unique id of a row)
--   * FK = foreign key (a link to a row in another table)
--   * Money is stored as WHOLE Uganda shillings (INTEGER). The shilling has no
--     practical decimals, and integers avoid floating-point rounding errors.
--   * CHECK rules make the database refuse impossible data even if the Python
--     code has a bug (a second line of defence).
-- ============================================================================

-- Staff who use the system (cashiers and managers). PINs are never stored in
-- plain text, only a salted hash.
CREATE TABLE IF NOT EXISTS staff (
    staff_id   INTEGER PRIMARY KEY,
    username   TEXT    NOT NULL UNIQUE,
    role       TEXT    NOT NULL CHECK (role IN ('cashier', 'manager')),
    pin_hash   TEXT    NOT NULL,
    salt       TEXT    NOT NULL
);

-- People who order. Only the minimum personal data is kept (name, phone).
-- consent = 1 records that the customer agreed to us storing their data.
-- anonymised_at is filled in when a customer asks to be forgotten: name and
-- phone are overwritten but their orders stay (needed for tax records).
CREATE TABLE IF NOT EXISTS customers (
    customer_id   INTEGER PRIMARY KEY,
    name          TEXT    NOT NULL,
    phone         TEXT    NOT NULL UNIQUE,          -- format 2567XXXXXXXX
    consent       INTEGER NOT NULL CHECK (consent IN (0, 1)),
    created_at    TEXT    NOT NULL,
    anonymised_at TEXT
);

-- Delivery riders.
CREATE TABLE IF NOT EXISTS riders (
    rider_id  INTEGER PRIMARY KEY,
    name      TEXT    NOT NULL,
    phone     TEXT    NOT NULL UNIQUE,
    active    INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

-- The menu. 'kind' lets the Python code rebuild the right class (Meal, Drink
-- or Dessert) when it loads a row.
CREATE TABLE IF NOT EXISTS menu_items (
    item_id  INTEGER PRIMARY KEY,
    kind     TEXT    NOT NULL CHECK (kind IN ('meal', 'drink', 'dessert')),
    name     TEXT    NOT NULL,
    price    INTEGER NOT NULL CHECK (price > 0),    -- UGX, VAT inclusive
    stock    INTEGER NOT NULL CHECK (stock >= 0)
);

-- One row per order (the "header").
CREATE TABLE IF NOT EXISTS orders (
    order_id     INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers (customer_id),
    staff_id     INTEGER NOT NULL REFERENCES staff (staff_id),   -- who took it
    order_type   TEXT    NOT NULL CHECK (order_type IN ('PICKUP', 'DELIVERY')),
    status       TEXT    NOT NULL CHECK (status IN
                 ('NEW', 'PAID', 'PREPARING', 'READY',
                  'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')),
    created_at   TEXT    NOT NULL,
    delivery_fee INTEGER NOT NULL DEFAULT 0 CHECK (delivery_fee >= 0),
    total        INTEGER NOT NULL CHECK (total >= 0),       -- what the customer pays
    vat_amount   INTEGER NOT NULL CHECK (vat_amount >= 0)   -- VAT contained in total
);

-- The lines of an order. This is a "junction table": an order has many items
-- and an item appears in many orders (many-to-many), so we need this table in
-- the middle. unit_price is a SNAPSHOT of the price at the time of the order,
-- so changing the menu price later does not change old orders.
CREATE TABLE IF NOT EXISTS order_items (
    order_id    INTEGER NOT NULL REFERENCES orders (order_id),
    item_id     INTEGER NOT NULL REFERENCES menu_items (item_id),
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    unit_price  INTEGER NOT NULL CHECK (unit_price > 0),
    PRIMARY KEY (order_id, item_id)                     -- composite primary key
);

-- Exactly one payment per order (UNIQUE on order_id makes it one-to-one).
CREATE TABLE IF NOT EXISTS payments (
    payment_id  INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL UNIQUE REFERENCES orders (order_id),
    method      TEXT    NOT NULL CHECK (method IN ('cash', 'mtn_momo', 'airtel_money')),
    amount      INTEGER NOT NULL CHECK (amount >= 0),
    reference   TEXT    NOT NULL,
    paid_at     TEXT    NOT NULL
);

-- Extra details only DELIVERY orders have (kept out of orders so pickup rows
-- do not carry empty columns). rider_id stays empty until a rider is assigned.
CREATE TABLE IF NOT EXISTS deliveries (
    order_id  INTEGER PRIMARY KEY REFERENCES orders (order_id),
    address   TEXT    NOT NULL,
    rider_id  INTEGER REFERENCES riders (rider_id)
);

-- Tax receipt issued for each paid order. fiscal_ref is a SIMULATED reference
-- in this learning project; a real system would store the fiscal document
-- number returned by the tax authority's e-invoicing system.
CREATE TABLE IF NOT EXISTS receipts (
    receipt_id  INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL UNIQUE REFERENCES orders (order_id),
    receipt_no  TEXT    NOT NULL UNIQUE,
    vat_amount  INTEGER NOT NULL,
    fiscal_ref  TEXT    NOT NULL,
    issued_at   TEXT    NOT NULL
);

-- Indexes make common searches fast (reports by date, orders by customer).
CREATE INDEX IF NOT EXISTS idx_orders_created  ON orders (created_at);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders (customer_id);
CREATE INDEX IF NOT EXISTS idx_items_item      ON order_items (item_id);
