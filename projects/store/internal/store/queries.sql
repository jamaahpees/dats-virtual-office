-- name: GetProductByID :one
SELECT * FROM products WHERE id = ?;

-- name: GetProductBySlug :one
SELECT * FROM products WHERE slug = ?;

-- name: ListActiveProducts :many
SELECT * FROM products
WHERE is_active = 1
ORDER BY created_at DESC
LIMIT ? OFFSET ?;

-- name: ListFeaturedProducts :many
SELECT * FROM products
WHERE is_active = 1 AND is_featured = 1
ORDER BY created_at DESC;

-- name: SearchProducts :many
SELECT p.* FROM products p
WHERE p.is_active = 1
  AND (:query = '' OR p.title LIKE '%' || :query || '%' OR p.description LIKE '%' || :query || '%')
  AND (:category_id IS NULL OR p.category_id = :category_id)
ORDER BY
  CASE WHEN :sort = 'price_asc'  THEN p.price_cents END ASC,
  CASE WHEN :sort = 'price_desc' THEN p.price_cents END DESC,
  CASE WHEN :sort = 'featured'   THEN p.is_featured END DESC,
  p.created_at DESC
LIMIT ? OFFSET ?;

-- name: CountSearchProducts :one
SELECT COUNT(*) FROM products p
WHERE p.is_active = 1
  AND (:query = '' OR p.title LIKE '%' || :query || '%' OR p.description LIKE '%' || :query || '%')
  AND (:category_id IS NULL OR p.category_id = :category_id);

-- name: CreateProduct :one
INSERT INTO products (
    slug, title, description, cover_url, price_cents, original_price_cents,
    file_path, file_size_bytes, file_name, category_id,
    is_featured, is_active, stock, max_downloads, download_expiry_hours
) VALUES (
    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
)
RETURNING *;

-- name: UpdateProduct :one
UPDATE products
SET
    slug = ?, title = ?, description = ?, cover_url = ?,
    price_cents = ?, original_price_cents = ?,
    file_path = ?, file_size_bytes = ?, file_name = ?, category_id = ?,
    is_featured = ?, is_active = ?, stock = ?,
    max_downloads = ?, download_expiry_hours = ?,
    updated_at = CURRENT_TIMESTAMP
WHERE id = ?
RETURNING *;

-- name: DeleteProduct :exec
DELETE FROM products WHERE id = ?;

-- name: ListCategories :many
SELECT * FROM categories ORDER BY sort_order ASC, name ASC;

-- name: GetCategoryBySlug :one
SELECT * FROM categories WHERE slug = ?;

-- name: CreateCategory :one
INSERT INTO categories (slug, name, description, sort_order)
VALUES (?, ?, ?, ?)
RETURNING *;

-- name: DeleteCategory :exec
DELETE FROM categories WHERE id = ?;

-- name: CreateOrder :one
INSERT INTO orders (
    code, customer_email, customer_name,
    subtotal_cents, discount_cents, fee_cents, total_cents,
    status, payment_provider, payment_method,
    qr_payload, qr_expires_at, ip_address, user_agent
) VALUES (
    ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?
)
RETURNING *;

-- name: GetOrderByCode :one
SELECT * FROM orders WHERE code = ?;

-- name: GetOrderByID :one
SELECT * FROM orders WHERE id = ?;

-- name: GetOrderByPaymentRef :one
SELECT * FROM orders WHERE payment_ref = ? ORDER BY id DESC LIMIT 1;

-- name: UpdateOrderStatus :exec
UPDATE orders
SET status = ?, updated_at = CURRENT_TIMESTAMP,
    paid_at = CASE WHEN ? = 'paid' THEN CURRENT_TIMESTAMP ELSE paid_at END,
    fulfilled_at = CASE WHEN ? = 'completed' THEN CURRENT_TIMESTAMP ELSE fulfilled_at END,
    expired_at = CASE WHEN ? = 'expired' THEN CURRENT_TIMESTAMP ELSE expired_at END
WHERE id = ?;

-- name: UpdateOrderPayment :exec
UPDATE orders
SET payment_ref = ?, qr_payload = ?, qr_expires_at = ?, updated_at = CURRENT_TIMESTAMP
WHERE id = ?;

-- name: ListOrders :many
SELECT * FROM orders
WHERE (:status = '' OR status = :status)
ORDER BY created_at DESC
LIMIT ? OFFSET ?;

-- name: CountOrders :one
SELECT COUNT(*) FROM orders
WHERE (:status = '' OR status = :status);

-- name: ListPendingOrders :many
SELECT * FROM orders WHERE status = 'pending' AND qr_expires_at IS NOT NULL
ORDER BY created_at ASC LIMIT 100;

-- name: CreateOrderItem :exec
INSERT INTO order_items (
    order_id, product_id, title_snapshot, price_cents_snapshot, qty,
    download_token, max_downloads, expires_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?);

-- name: ListOrderItems :many
SELECT * FROM order_items WHERE order_id = ?;

-- name: GetOrderItemByToken :one
SELECT * FROM order_items WHERE download_token = ?;

-- name: IncrementDownloadCount :exec
UPDATE order_items SET download_count = download_count + 1 WHERE id = ?;

-- name: CreateDownload :exec
INSERT INTO downloads (order_item_id, ip_address, user_agent)
VALUES (?, ?, ?);

-- name: CountDownloadsByItem :one
SELECT COUNT(*) FROM downloads WHERE order_item_id = ?;

-- name: GetAdminByEmail :one
SELECT * FROM admins WHERE email = ?;

-- name: GetAdminByID :one
SELECT * FROM admins WHERE id = ?;

-- name: ListAdmins :many
SELECT * FROM admins ORDER BY created_at ASC;

-- name: CreateAdmin :exec
INSERT INTO admins (email, password_hash, name, role)
VALUES (?, ?, ?, ?);

-- name: UpdateAdminLastLogin :exec
UPDATE admins SET last_login_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE id = ?;

-- name: DeleteAdmin :exec
DELETE FROM admins WHERE id = ?;

-- name: GetSetting :one
SELECT value FROM settings WHERE key = ?;

-- name: UpsertSetting :exec
INSERT INTO settings (key, value, updated_by)
VALUES (?, ?, ?)
ON CONFLICT(key) DO UPDATE SET
    value = excluded.value,
    updated_by = excluded.updated_by,
    updated_at = CURRENT_TIMESTAMP;

-- name: ListSettings :many
SELECT key, value FROM settings ORDER BY key;

-- name: UpsertPaymentSession :exec
INSERT INTO payment_sessions (provider, session_data, expires_at)
VALUES ('gopay', ?, ?)
ON CONFLICT(provider) DO UPDATE SET
    session_data = excluded.session_data,
    expires_at = excluded.expires_at,
    updated_at = CURRENT_TIMESTAMP;

-- name: GetPaymentSession :one
SELECT * FROM payment_sessions WHERE provider = 'gopay';

-- name: DeletePaymentSession :exec
DELETE FROM payment_sessions WHERE provider = 'gopay';

-- name: DashboardRevenue :one
SELECT
    COALESCE(SUM(total_cents), 0) AS revenue,
    COUNT(*) AS order_count
FROM orders
WHERE status IN ('paid', 'completed')
  AND created_at >= ?;

-- name: DashboardRecentOrders :many
SELECT * FROM orders ORDER BY created_at DESC LIMIT 10;

-- name: DashboardTopProducts :many
SELECT
    oi.title_snapshot AS title,
    SUM(oi.qty) AS qty_sold,
    SUM(oi.price_cents_snapshot * oi.qty) AS revenue
FROM order_items oi
JOIN orders o ON o.id = oi.order_id
WHERE o.status IN ('paid', 'completed')
GROUP BY oi.product_id, oi.title_snapshot
ORDER BY revenue DESC
LIMIT 5;

-- name: DailyRevenue :many
SELECT
    DATE(o.created_at) AS day,
    COUNT(*) AS orders,
    COALESCE(SUM(o.total_cents), 0) AS revenue
FROM orders o
WHERE o.status IN ('paid', 'completed')
  AND o.created_at >= ?
GROUP BY DATE(o.created_at)
ORDER BY day ASC;

-- name: CustomerList :many
SELECT
    customer_email AS email,
    MAX(customer_name) AS name,
    COUNT(*) AS order_count,
    SUM(total_cents) AS total_spent,
    MAX(created_at) AS last_order_at
FROM orders
WHERE status IN ('paid', 'completed')
GROUP BY customer_email
ORDER BY last_order_at DESC
LIMIT ? OFFSET ?;

-- name: CountCustomers :one
SELECT COUNT(DISTINCT customer_email) FROM orders WHERE status IN ('paid', 'completed');
