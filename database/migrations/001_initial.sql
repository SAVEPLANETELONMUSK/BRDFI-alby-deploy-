PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS platform_integrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_name TEXT NOT NULL,
    provider_type TEXT NOT NULL,
    integration_status TEXT NOT NULL DEFAULT 'planned'
        CHECK (integration_status IN
        ('planned', 'pending_approval', 'approved', 'suspended')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS donation_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_code TEXT NOT NULL UNIQUE,
    platform_id INTEGER,
    platform_account_ref TEXT,
    suggested_amount_usd_cents INTEGER NOT NULL DEFAULT 300,
    selected_amount_usd_cents INTEGER,
    currency TEXT NOT NULL DEFAULT 'USD',
    payment_network TEXT,
    status TEXT NOT NULL DEFAULT 'created'
        CHECK (status IN (
            'created', 'delivered', 'accepted',
            'declined', 'expired', 'paid', 'cancelled'
        )),
    purpose TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TEXT,
    FOREIGN KEY (platform_id) REFERENCES platform_integrations(id),
    CHECK (suggested_amount_usd_cents > 0),
    CHECK (
        selected_amount_usd_cents IS NULL
        OR selected_amount_usd_cents > 0
    )
);

CREATE TABLE IF NOT EXISTS request_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    event_details TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (request_id) REFERENCES donation_requests(id)
);

CREATE TABLE IF NOT EXISTS payment_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    network TEXT NOT NULL,
    asset TEXT NOT NULL,
    amount_atomic TEXT,
    usd_amount_cents INTEGER NOT NULL,
    transaction_reference TEXT UNIQUE,
    payment_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (payment_status IN (
            'pending', 'confirmed', 'failed', 'expired'
        )),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    confirmed_at TEXT,
    FOREIGN KEY (request_id) REFERENCES donation_requests(id)
);

CREATE INDEX IF NOT EXISTS idx_requests_status
ON donation_requests(status);

CREATE INDEX IF NOT EXISTS idx_request_events_request
ON request_events(request_id);

CREATE INDEX IF NOT EXISTS idx_payments_request
ON payment_attempts(request_id);
