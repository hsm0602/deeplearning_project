USE ecommerce;

SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE refunds;
TRUNCATE TABLE shipments;
TRUNCATE TABLE payments;
TRUNCATE TABLE order_items;
TRUNCATE TABLE orders;
TRUNCATE TABLE products;
TRUNCATE TABLE categories;
TRUNCATE TABLE customers;
TRUNCATE TABLE coupons;
SET FOREIGN_KEY_CHECKS = 1;

-- =========================================================
-- 1) customers (100명)
-- =========================================================
INSERT INTO customers (signup_at, gender, age_group, region, marketing_channel, is_vip)
SELECT
  NOW() - INTERVAL FLOOR(RAND() * 120) DAY,
  ELT(FLOOR(1 + RAND() * 3), 'unknown','female','male'),
  ELT(FLOOR(1 + RAND() * 6), 'unknown','20s','30s','40s','50s','60plus'),
  ELT(FLOOR(1 + RAND() * 5), 'Seoul','Busan','Incheon','Daegu','Daejeon'),
  ELT(FLOOR(1 + RAND() * 6), 'organic','paid_search','paid_social','referral','email','affiliate'),
  IF(RAND() < 0.15, 1, 0)
FROM
  (SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5) a,
  (SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4) b,
  (SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5) c
LIMIT 100;

-- =========================================================
-- 2) categories
-- =========================================================
INSERT INTO categories (name, parent_category_id) VALUES
('Electronics', NULL),
('Fashion', NULL),
('Home', NULL),
('Sports', NULL);

INSERT INTO categories (name, parent_category_id) VALUES
('Mobile', 1),
('Laptop', 1),
('Men Clothing', 2),
('Women Clothing', 2),
('Kitchen', 3),
('Fitness', 4);

-- =========================================================
-- 3) products (60개)
-- =========================================================
INSERT INTO products (category_id, name, brand, price, is_active)
SELECT
  c.category_id,
  CONCAT(c.name, ' Product ', seq),
  ELT(FLOOR(1 + RAND() * 4), 'BrandA','BrandB','BrandC','BrandD'),
  FLOOR(5000 + RAND() * 500000) / 10,
  1
FROM categories c
JOIN (
  SELECT 1 seq UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL
  SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9 UNION ALL SELECT 10
) s
LIMIT 60;

-- =========================================================
-- 4) coupons
-- =========================================================
INSERT INTO coupons (code, discount_type, discount_value, start_at, end_at, is_active) VALUES
('WELCOME10','percent',10,NOW()-INTERVAL 180 DAY,NOW()+INTERVAL 180 DAY,1),
('SALE5000','amount',5000,NOW()-INTERVAL 90 DAY,NOW()+INTERVAL 30 DAY,1),
('VIP20','percent',20,NOW()-INTERVAL 365 DAY,NOW()+INTERVAL 365 DAY,1);

-- =========================================================
-- 5) orders (300건)
-- =========================================================
INSERT INTO orders (customer_id, order_at, status, total_amount, payment_method, coupon_id)
SELECT
  c.customer_id,
  NOW() - INTERVAL FLOOR(RAND() * 90) DAY,
  ELT(FLOOR(1 + RAND() * 6), 'created','paid','shipped','delivered','cancelled','refunded'),
  FLOOR(10000 + RAND() * 500000) / 10,
  ELT(FLOOR(1 + RAND() * 4), 'card','bank','wallet','cash'),
  IF(RAND() < 0.3, (SELECT coupon_id FROM coupons ORDER BY RAND() LIMIT 1), NULL)
FROM customers c
ORDER BY RAND()
LIMIT 300;

-- =========================================================
-- 6) order_items
-- =========================================================
INSERT INTO order_items (order_id, product_id, quantity, unit_price, discount_amount)
SELECT
  o.order_id,
  p.product_id,
  FLOOR(1 + RAND() * 3),
  p.price,
  IF(RAND() < 0.3, FLOOR(RAND() * 5000), 0)
FROM orders o
JOIN products p
ORDER BY RAND()
LIMIT 600;

-- =========================================================
-- 7) payments
-- =========================================================
INSERT INTO payments (order_id, paid_at, amount, method, status)
SELECT
  o.order_id,
  o.order_at + INTERVAL FLOOR(RAND() * 2) DAY,
  o.total_amount,
  o.payment_method,
  ELT(FLOOR(1 + RAND() * 3), 'authorized','captured','refunded')
FROM orders o
WHERE o.status IN ('paid','shipped','delivered','refunded');

-- =========================================================
-- 8) shipments
-- =========================================================
INSERT INTO shipments (order_id, shipped_at, delivered_at, carrier, status)
SELECT
  o.order_id,
  o.order_at + INTERVAL FLOOR(1 + RAND() * 3) DAY,
  o.order_at + INTERVAL FLOOR(3 + RAND() * 7) DAY,
  ELT(FLOOR(1 + RAND() * 3), 'CJ','LOTTE','HANJIN'),
  ELT(FLOOR(1 + RAND() * 4), 'pending','shipped','delivered','returned')
FROM orders o
WHERE o.status IN ('shipped','delivered','refunded');

-- =========================================================
-- 9) refunds
-- =========================================================
INSERT INTO refunds (order_id, refund_at, amount, reason, status)
SELECT
  o.order_id,
  o.order_at + INTERVAL FLOOR(5 + RAND() * 10) DAY,
  o.total_amount,
  ELT(FLOOR(1 + RAND() * 5), 'change_mind','defect','delay','wrong_item','other'),
  ELT(FLOOR(1 + RAND() * 4), 'requested','approved','rejected','completed')
FROM orders o
WHERE o.status = 'refunded';
