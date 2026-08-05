-- Adds ticket priority, category, and an updated_at stamp.
--
-- Apply with the Lakebase endpoint credentials, e.g.
--   databricks psql --project ticket-system -- -f sql/001_priority_category_updated_at.sql

ALTER TABLE tickets ADD COLUMN IF NOT EXISTS priority   VARCHAR(20) NOT NULL DEFAULT 'medium';
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS category   VARCHAR(50) NOT NULL DEFAULT 'other';
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP;

-- Existing rows have never been updated, so updated_at starts at created_at.
UPDATE tickets SET updated_at = created_at WHERE updated_at > created_at;

-- Keep the columns honest: the app writes these values, nothing else should.
ALTER TABLE tickets DROP CONSTRAINT IF EXISTS tickets_status_check;
ALTER TABLE tickets ADD  CONSTRAINT tickets_status_check
    CHECK (status IN ('open', 'in_progress', 'resolved'));

ALTER TABLE tickets DROP CONSTRAINT IF EXISTS tickets_priority_check;
ALTER TABLE tickets ADD  CONSTRAINT tickets_priority_check
    CHECK (priority IN ('low', 'medium', 'high', 'urgent'));

-- The conversation is always fetched by ticket, and the list sorts by status.
CREATE INDEX IF NOT EXISTS idx_ticket_messages_ticket_id ON ticket_messages (ticket_id);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets (status);
