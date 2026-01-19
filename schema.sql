-- =========================================================
-- Ecommerce Analytics Schema (MySQL 8.x)
-- 목적: NL→SQL Agent 데모/과제용 분석 스키마
-- 특징: FK/인덱스/코멘트(메타데이터) 포함
-- =========================================================

CREATE DATABASE IF NOT EXISTS ecommerce
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;

USE ecommerce;

-- 안전하게 재실행 가능하도록 (순서 중요: 자식 → 부모)
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS refunds;
DROP TABLE IF EXISTS shipments;
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS coupons;
SET FOREIGN_KEY_CHECKS = 1;

-- =========================================================
-- 1) customers: 고객 마스터
-- =========================================================
CREATE TABLE customers (
  customer_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '고객 고유 ID',
  signup_at DATETIME NOT NULL COMMENT '가입 일시(UTC 또는 서버 TZ 기준)',
  gender ENUM('unknown','female','male') NOT NULL DEFAULT 'unknown' COMMENT '성별',
  age_group ENUM('unknown','10s','20s','30s','40s','50s','60plus') NOT NULL DEFAULT 'unknown' COMMENT '연령대(분석용 버킷)',
  region VARCHAR(64) NOT NULL COMMENT '거주/활동 지역(예: Seoul, Busan)',
  marketing_channel ENUM('unknown','organic','paid_search','paid_social','referral','email','affiliate') NOT NULL DEFAULT 'unknown' COMMENT '유입 채널',
  is_vip TINYINT(1) NOT NULL DEFAULT 0 COMMENT 'VIP 여부(1=VIP)'
) COMMENT='고객 차원 테이블(고객 속성/세그먼트 분석)';

CREATE INDEX idx_customers_signup_at ON customers(signup_at);
CREATE INDEX idx_customers_region ON customers(region);
CREATE INDEX idx_customers_channel ON customers(marketing_channel);

-- =========================================================
-- 2) categories: 카테고리(계층형)
-- =========================================================
CREATE TABLE categories (
  category_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '카테고리 ID',
  parent_category_id BIGINT NULL COMMENT '상위 카테고리 ID(최상위는 NULL)',
  name VARCHAR(128) NOT NULL COMMENT '카테고리명',
  CONSTRAINT fk_categories_parent
    FOREIGN KEY (parent_category_id) REFERENCES categories(category_id)
    ON DELETE SET NULL ON UPDATE CASCADE
) COMMENT='상품 카테고리(계층 구조)';

CREATE INDEX idx_categories_parent ON categories(parent_category_id);
CREATE INDEX idx_categories_name ON categories(name);

-- =========================================================
-- 3) products: 상품 마스터
-- =========================================================
CREATE TABLE products (
  product_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '상품 ID',
  category_id BIGINT NOT NULL COMMENT '카테고리 ID(FK)',
  name VARCHAR(256) NOT NULL COMMENT '상품명',
  brand VARCHAR(128) NULL COMMENT '브랜드명',
  price DECIMAL(12,2) NOT NULL COMMENT '정가(표준 가격)',
  is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '판매중 여부(1=판매중)'
) COMMENT='상품 차원 테이블(상품/카테고리/브랜드 분석)';

ALTER TABLE products
  ADD CONSTRAINT fk_products_category
  FOREIGN KEY (category_id) REFERENCES categories(category_id)
  ON DELETE RESTRICT ON UPDATE CASCADE;

CREATE INDEX idx_products_category ON products(category_id);
CREATE INDEX idx_products_brand ON products(brand);
CREATE INDEX idx_products_active ON products(is_active);

-- =========================================================
-- 4) coupons: 쿠폰 마스터 (옵션)
-- =========================================================
CREATE TABLE coupons (
  coupon_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '쿠폰 ID',
  code VARCHAR(64) NOT NULL UNIQUE COMMENT '쿠폰 코드',
  discount_type ENUM('percent','amount') NOT NULL COMMENT '할인 타입(비율/정액)',
  discount_value DECIMAL(12,2) NOT NULL COMMENT '할인 값(percent면 0~100, amount면 금액)',
  start_at DATETIME NULL COMMENT '사용 가능 시작일',
  end_at DATETIME NULL COMMENT '사용 가능 종료일',
  is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '활성 여부'
) COMMENT='쿠폰 차원 테이블(쿠폰/프로모션 분석)';

CREATE INDEX idx_coupons_active ON coupons(is_active);
CREATE INDEX idx_coupons_period ON coupons(start_at, end_at);

-- =========================================================
-- 5) orders: 주문 헤더(팩트)
-- =========================================================
CREATE TABLE orders (
  order_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '주문 ID',
  customer_id BIGINT NOT NULL COMMENT '고객 ID(FK)',
  order_at DATETIME NOT NULL COMMENT '주문 생성 시각',
  status ENUM('created','paid','shipped','delivered','cancelled','refunded') NOT NULL COMMENT '주문 상태',
  total_amount DECIMAL(12,2) NOT NULL COMMENT '주문 총액(할인/배송비 포함 정책에 따라 정의 필요)',
  payment_method ENUM('card','bank','wallet','cash','unknown') NOT NULL DEFAULT 'unknown' COMMENT '대표 결제수단(요약)',
  coupon_id BIGINT NULL COMMENT '적용 쿠폰 ID(FK, 없으면 NULL)'
) COMMENT='주문 팩트(주문 단위 분석의 중심)';

ALTER TABLE orders
  ADD CONSTRAINT fk_orders_customer
  FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
  ON DELETE RESTRICT ON UPDATE CASCADE;

ALTER TABLE orders
  ADD CONSTRAINT fk_orders_coupon
  FOREIGN KEY (coupon_id) REFERENCES coupons(coupon_id)
  ON DELETE SET NULL ON UPDATE CASCADE;

CREATE INDEX idx_orders_order_at ON orders(order_at);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_coupon ON orders(coupon_id);

-- =========================================================
-- 6) order_items: 주문 상세(라인아이템 팩트)
-- =========================================================
CREATE TABLE order_items (
  order_item_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '주문 상품(라인) ID',
  order_id BIGINT NOT NULL COMMENT '주문 ID(FK)',
  product_id BIGINT NOT NULL COMMENT '상품 ID(FK)',
  quantity INT NOT NULL COMMENT '수량',
  unit_price DECIMAL(12,2) NOT NULL COMMENT '단가(주문 시점 기준)',
  discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0 COMMENT '라인 할인금액(쿠폰/프로모션 분배 등)'
) COMMENT='주문 상세 팩트(상품/카테고리/브랜드별 매출 분석)';

ALTER TABLE order_items
  ADD CONSTRAINT fk_items_order
  FOREIGN KEY (order_id) REFERENCES orders(order_id)
  ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE order_items
  ADD CONSTRAINT fk_items_product
  FOREIGN KEY (product_id) REFERENCES products(product_id)
  ON DELETE RESTRICT ON UPDATE CASCADE;

CREATE INDEX idx_items_order ON order_items(order_id);
CREATE INDEX idx_items_product ON order_items(product_id);

-- =========================================================
-- 7) payments: 결제(이벤트/팩트)
-- =========================================================
CREATE TABLE payments (
  payment_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '결제 ID',
  order_id BIGINT NOT NULL COMMENT '주문 ID(FK)',
  paid_at DATETIME NOT NULL COMMENT '결제 시각',
  amount DECIMAL(12,2) NOT NULL COMMENT '결제 금액',
  method ENUM('card','bank','wallet','cash','unknown') NOT NULL DEFAULT 'unknown' COMMENT '결제 수단',
  status ENUM('authorized','captured','failed','refunded') NOT NULL COMMENT '결제 상태'
) COMMENT='결제 팩트(매출은 payments 기준으로 정의할 수도 있음)';

ALTER TABLE payments
  ADD CONSTRAINT fk_payments_order
  FOREIGN KEY (order_id) REFERENCES orders(order_id)
  ON DELETE CASCADE ON UPDATE CASCADE;

CREATE INDEX idx_payments_paid_at ON payments(paid_at);
CREATE INDEX idx_payments_order ON payments(order_id);
CREATE INDEX idx_payments_status ON payments(status);

-- =========================================================
-- 8) shipments: 배송(이벤트/팩트)
-- =========================================================
CREATE TABLE shipments (
  shipment_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '배송 ID',
  order_id BIGINT NOT NULL COMMENT '주문 ID(FK)',
  shipped_at DATETIME NULL COMMENT '출고 시각',
  delivered_at DATETIME NULL COMMENT '배송 완료 시각',
  carrier VARCHAR(64) NULL COMMENT '택배사',
  status ENUM('pending','shipped','delivered','returned','lost') NOT NULL DEFAULT 'pending' COMMENT '배송 상태'
) COMMENT='배송 팩트(리드타임/지역별 배송 성능 분석)';

ALTER TABLE shipments
  ADD CONSTRAINT fk_shipments_order
  FOREIGN KEY (order_id) REFERENCES orders(order_id)
  ON DELETE CASCADE ON UPDATE CASCADE;

CREATE INDEX idx_shipments_order ON shipments(order_id);
CREATE INDEX idx_shipments_status ON shipments(status);
CREATE INDEX idx_shipments_delivered_at ON shipments(delivered_at);

-- =========================================================
-- 9) refunds: 환불(이벤트/팩트)
-- =========================================================
CREATE TABLE refunds (
  refund_id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '환불 ID',
  order_id BIGINT NOT NULL COMMENT '주문 ID(FK)',
  refund_at DATETIME NOT NULL COMMENT '환불 시각',
  amount DECIMAL(12,2) NOT NULL COMMENT '환불 금액',
  reason ENUM('change_mind','defect','delay','wrong_item','other') NOT NULL DEFAULT 'other' COMMENT '환불 사유(분석용)',
  status ENUM('requested','approved','rejected','completed') NOT NULL DEFAULT 'requested' COMMENT '환불 상태'
) COMMENT='환불 팩트(환불률/사유/금액 분석)';

ALTER TABLE refunds
  ADD CONSTRAINT fk_refunds_order
  FOREIGN KEY (order_id) REFERENCES orders(order_id)
  ON DELETE CASCADE ON UPDATE CASCADE;

CREATE INDEX idx_refunds_refund_at ON refunds(refund_at);
CREATE INDEX idx_refunds_order ON refunds(order_id);
CREATE INDEX idx_refunds_status ON refunds(status);
