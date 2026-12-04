-- Reporting tables (SQLite syntax; standard SQL apart from date helpers)
DROP TABLE IF EXISTS clean_orders;
CREATE TABLE clean_orders (
    order_id          TEXT PRIMARY KEY,
    order_created_at  TEXT NOT NULL,      -- ISO timestamp
    branch            TEXT NOT NULL,
    channel           TEXT NOT NULL,
    category          TEXT NOT NULL,
    order_value_inr   REAL NOT NULL CHECK (order_value_inr > 0),
    status            TEXT NOT NULL CHECK (status IN ('Delivered','Returned','Cancelled','In Transit')),
    dispatched_at     TEXT,
    delivered_at      TEXT,
    promised_tat_hrs  INTEGER NOT NULL,
    month             TEXT NOT NULL,      -- YYYY-MM
    iso_week          TEXT NOT NULL,
    tat_hrs           REAL,
    tat_measured      INTEGER NOT NULL,
    on_time           INTEGER             -- 1/0, NULL when not delivered
);

DROP TABLE IF EXISTS billing;
CREATE TABLE billing (
    invoice_no          TEXT PRIMARY KEY,
    order_id            TEXT NOT NULL,
    invoice_date        TEXT NOT NULL,
    invoice_amount_inr  REAL NOT NULL
);

DROP TABLE IF EXISTS monthly_targets;
CREATE TABLE monthly_targets (
    month               TEXT NOT NULL,
    branch              TEXT NOT NULL,
    target_orders       INTEGER NOT NULL,
    target_revenue_inr  REAL NOT NULL,
    target_on_time_pct  REAL NOT NULL,
    PRIMARY KEY (month, branch)
);
