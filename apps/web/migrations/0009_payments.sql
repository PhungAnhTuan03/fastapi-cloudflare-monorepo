CREATE TABLE IF NOT EXISTS payment_orders (
	id INTEGER PRIMARY KEY AUTOINCREMENT,
	public_id TEXT NOT NULL UNIQUE,
	user_id INTEGER NOT NULL,
	provider TEXT NOT NULL DEFAULT 'momo',
	provider_order_id TEXT NOT NULL UNIQUE,
	request_id TEXT NOT NULL UNIQUE,
	amount INTEGER NOT NULL,
	currency TEXT NOT NULL DEFAULT 'VND',
	status TEXT NOT NULL DEFAULT 'pending',
	provider_transaction_id TEXT,
	result_code INTEGER,
	provider_message TEXT,
	created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
	updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
	paid_at TEXT,
	FOREIGN KEY (user_id) REFERENCES auth_users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_payment_orders_user ON payment_orders (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payment_orders_status ON payment_orders (status, created_at DESC);

CREATE TABLE IF NOT EXISTS payment_order_items (
	id INTEGER PRIMARY KEY AUTOINCREMENT,
	payment_order_id INTEGER NOT NULL,
	course_id INTEGER NOT NULL,
	instructor_id INTEGER NOT NULL,
	amount INTEGER NOT NULL,
	currency TEXT NOT NULL DEFAULT 'VND',
	UNIQUE (payment_order_id, course_id),
	FOREIGN KEY (payment_order_id) REFERENCES payment_orders(id) ON DELETE CASCADE,
	FOREIGN KEY (course_id) REFERENCES instructor_courses(id) ON DELETE RESTRICT,
	FOREIGN KEY (instructor_id) REFERENCES auth_users(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_payment_order_items_order ON payment_order_items (payment_order_id);
