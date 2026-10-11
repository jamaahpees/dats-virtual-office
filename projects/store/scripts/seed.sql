-- Seed data for categories
INSERT INTO categories (id, slug, name, description, sort_order) VALUES
(1, 'ebook', 'Ebook & Panduan', 'Koleksi buku digital dan tutorial komprehensif', 1),
(2, 'source-code', 'Source Code & Boilerplate', 'Source code siap pakai untuk mempercepat proses development', 2),
(3, 'design-asset', 'Aset Desain & UI Kit', 'Komponen UI, template desain, dan aset grafis berkualitas', 3)
ON CONFLICT(id) DO NOTHING;

-- Seed data for products
INSERT INTO products (
    slug, title, description, cover_url, price_cents, original_price_cents,
    file_path, file_size_bytes, file_name, category_id, is_featured, is_active, stock, max_downloads, download_expiry_hours
) VALUES
(
    'panduan-devops-modern-2026',
    'Panduan Lengkap DevOps & Cloud Architecture 2026',
    'Buku panduan praktis implementasi CI/CD, Docker, Kubernetes, Nginx, dan Cloudflare Tunnel untuk production environment.',
    'https://images.unsplash.com/photo-1618401471353-b98aedd04e11?w=800&auto=format&fit=crop&q=80',
    99000, 150000, 'sample_devops.pdf', 14500000, 'Panduan-DevOps-2026.pdf', 1, 1, 1, -1, 5, 72
),
(
    'saas-boilerplate-go-echo',
    'SaaS Boilerplate Go + Echo + Tailwind',
    'Source code production-ready micro-SaaS lengkap dengan auth JWT, SQLite WAL mode, SSR Tailwind, dan payment QRIS gateway.',
    'https://images.unsplash.com/photo-1555066931-4365d14bab8c?w=800&auto=format&fit=crop&q=80',
    199000, 350000, 'sample_boilerplate.zip', 45000000, 'SaaS-Boilerplate-Go.zip', 2, 1, 1, -1, 5, 72
),
(
    'mastering-postgresql-performance',
    'Mastering Database Performance & Indexing',
    'Strategi optimasi query, indexing mendalam, replication, dan tuning memory untuk database dengan jutaan data.',
    'https://images.unsplash.com/photo-1544383835-bda2bc66a55d?w=800&auto=format&fit=crop&q=80',
    125000, 200000, 'sample_database.pdf', 22000000, 'Mastering-Database-Performance.pdf', 1, 1, 1, -1, 5, 72
),
(
    'flutter-ecommerce-ui-kit',
    'Modern Mobile Store UI Kit (Flutter)',
    'Paket lengkap lebih dari 40 screen mobile ecommerce siap pakai dengan dark mode dan clean architecture.',
    'https://images.unsplash.com/photo-1512941937669-90a1b58e7e9c?w=800&auto=format&fit=crop&q=80',
    149000, 250000, 'sample_flutter_ui.zip', 85000000, 'Flutter-Store-UIKit.zip', 3, 0, 1, -1, 5, 72
)
ON CONFLICT(slug) DO NOTHING;
