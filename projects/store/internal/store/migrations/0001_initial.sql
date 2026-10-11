-- =============================================================================
-- 0001_initial.sql — store.hanzserver.online
-- All money amounts are stored in integer cents (IDR Rupiah = no decimals,
-- so 10000 = Rp 10.000). Never use float/real for money.
-- =============================================================================

PRAGMA foreign_keys = ON;

-- -----------------------------------------------------------------------------
-- Categories (group products in the catalog)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT    NOT NULL UNIQUE,
    name        TEXT    NOT NULL,
    description TEXT    NOT NULL DEFAULT '',
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_categories_slug ON categories(slug);

-- -----------------------------------------------------------------------------
-- Products (digital goods: ebook, templates, assets)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS products (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    slug                  TEXT    NOT NULL UNIQUE,
    title                 TEXT    NOT NULL,
    description           TEXT    NOT NULL DEFAULT '',
    cover_url             TEXT    NOT NULL DEFAULT '',
    price_cents           INTEGER NOT NULL CHECK(price_cents >= 0),
    original_price_cents  INTEGER NOT NULL DEFAULT 0 CHECK(original_price_cents >= 0),
    file_path             TEXT    NOT NULL DEFAULT '',  -- relative to UPLOAD_DIR
    file_size_bytes       INTEGER NOT NULL DEFAULT 0,
    file_name             TEXT    NOT NULL DEFAULT '',  -- display name on download
    category_id           INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    is_featured           INTEGER NOT NULL DEFAULT 0,   -- 1 = show on hero/home
    is_active             INTEGER NOT NULL DEFAULT 1,   -- 0 = hidden from catalog
    stock                 INTEGER NOT NULL DEFAULT -1,  -- -1 = unlimited, >=0 = tracked
    max_downloads         INTEGER NOT NULL DEFAULT 5,   -- allowed downloads per order
    download_expiry_hours INTEGER NOT NULL DEFAULT 72,  -- link lifetime (default 3 days)
    created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_products_slug      ON products(slug);
CREATE INDEX IF NOT EXISTS idx_products_active    ON products(is_active, is_featured);
CREATE INDEX IF NOT EXISTS idx_products_category  ON products(category_id);

-- -----------------------------------------------------------------------------
-- Orders
-- -----------------------------------------------------------------------------
-- Status state machine:
--   pending -> paid -> fulfilled -> completed
--   pending -> expired
--   pending -> failed
--   paid    -> refunded
CREATE TABLE IF NOT EXISTS orders (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    code              TEXT    NOT NULL UNIQUE,          -- public short identifier (e.g. HNZ-2409-ABC1)
    customer_email    TEXT    NOT NULL,
    customer_name     TEXT    NOT NULL DEFAULT '',
    subtotal_cents    INTEGER NOT NULL DEFAULT 0,
    discount_cents    INTEGER NOT NULL DEFAULT 0,
    fee_cents         INTEGER NOT NULL DEFAULT 0,
    total_cents       INTEGER NOT NULL CHECK(total_cents >= 0),
    status            TEXT    NOT NULL DEFAULT 'pending'
                      CHECK(status IN ('pending', 'paid', 'expired', 'failed', 'refunded', 'completed')),
    payment_provider  TEXT    NOT NULL DEFAULT 'gopay'  -- 'gopay', 'manual', 'midtrans'
                      CHECK(payment_provider IN ('gopay', 'manual', 'midtrans')),
    payment_ref       TEXT    NOT NULL DEFAULT '',      -- provider transaction / invoice ID
    payment_method    TEXT    NOT NULL DEFAULT 'qris',  -- 'qris', 'bank_transfer', etc.
    qr_payload        TEXT    NOT NULL DEFAULT '',      -- raw EMVCo string for dynamic QRIS
    qr_expires_at     DATETIME,
    paid_at           DATETIME,
    expired_at        DATETIME,
    fulfilled_at      DATETIME,                         -- email sent / download enabled
    ip_address        TEXT    NOT NULL DEFAULT '',
    user_agent        TEXT    NOT NULL DEFAULT '',
    notes             TEXT    NOT NULL DEFAULT '',      -- admin internal notes
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_orders_code         ON orders(code);
CREATE INDEX IF NOT EXISTS idx_orders_status       ON orders(status, created_at);
CREATE INDEX IF NOT EXISTS idx_orders_email        ON orders(customer_email);
CREATE INDEX IF NOT EXISTS idx_orders_payment_ref  ON orders(payment_ref);

-- -----------------------------------------------------------------------------
-- Order Items (snapshot price & product details so changes don't rewrite history)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS order_items (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id             INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id           INTEGER REFERENCES products(id) ON DELETE SET NULL,
    title_snapshot       TEXT    NOT NULL,
    price_cents_snapshot INTEGER NOT NULL,
    qty                  INTEGER NOT NULL DEFAULT 1 CHECK(qty > 0),
    download_token       TEXT    NOT NULL UNIQUE,       -- random UUID per item
    download_count       INTEGER NOT NULL DEFAULT 0,
    max_downloads        INTEGER NOT NULL DEFAULT 5,
    expires_at           DATETIME NOT NULL,
    created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_token ON order_items(download_token);

-- -----------------------------------------------------------------------------
-- Downloads (audit log of every customer download attempt)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS downloads (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    order_item_id  INTEGER NOT NULL REFERENCES order_items(id) ON DELETE CASCADE,
    ip_address     TEXT    NOT NULL DEFAULT '',
    user_agent     TEXT    NOT NULL DEFAULT '',
    downloaded_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_downloads_item ON downloads(order_item_id);

-- -----------------------------------------------------------------------------
-- Admins (staff + superadmin)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS admins (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    email          TEXT    NOT NULL UNIQUE,
    password_hash  TEXT    NOT NULL,
    name           TEXT    NOT NULL,
    role           TEXT    NOT NULL DEFAULT 'admin' CHECK(role IN ('superadmin', 'admin', 'staff')),
    is_active      INTEGER NOT NULL DEFAULT 1,
    last_login_at  DATETIME,
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_admins_email ON admins(email);

-- -----------------------------------------------------------------------------
-- Settings (key-value store for runtime config edited via admin panel)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS settings (
    key         TEXT    PRIMARY KEY,
    value       TEXT    NOT NULL,
    updated_by  INTEGER REFERENCES admins(id) ON DELETE SET NULL,
    updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -----------------------------------------------------------------------------
-- Payment sessions (holds GoPay token/cookies so we survive app restarts)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS payment_sessions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    provider      TEXT    NOT NULL UNIQUE,              -- 'gopay'
    session_data  TEXT    NOT NULL,                     -- JSON blob (token, cookies, phone, merchant_id)
    expires_at    DATETIME,
    updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
