/**
 * Database initialisation script for the cloud sync server.
 *
 * Run once:  node init-db.js
 *
 * Requires a running PostgreSQL instance.
 * Configure via DATABASE_URL env var or defaults to localhost:5432/edgeai_sync.
 */

const { Pool } = require("pg");

const DATABASE_URL =
  process.env.DATABASE_URL || "postgresql://postgres:postgres@localhost:5432/edgeai_sync";

const schema = `
-- Devices that sync with the cloud
CREATE TABLE IF NOT EXISTS devices (
    id          TEXT PRIMARY KEY,
    first_seen  TIMESTAMP DEFAULT NOW(),
    last_sync   TIMESTAMP DEFAULT NOW()
);

-- Conversations (one per device-local conversation)
CREATE TABLE IF NOT EXISTS conversations (
    id              SERIAL PRIMARY KEY,
    device_id       TEXT NOT NULL REFERENCES devices(id),
    local_id        INTEGER NOT NULL,
    title           TEXT DEFAULT 'New Chat',
    summary         TEXT DEFAULT '',
    created_at      TIMESTAMP,
    UNIQUE (device_id, local_id)
);

-- Messages
CREATE TABLE IF NOT EXISTS messages (
    id                  SERIAL PRIMARY KEY,
    conversation_id     INTEGER NOT NULL REFERENCES conversations(id),
    device_id           TEXT NOT NULL,
    local_id            INTEGER NOT NULL,
    role                TEXT NOT NULL,
    content             TEXT NOT NULL,
    timestamp           TIMESTAMP,
    UNIQUE (device_id, local_id)
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation
    ON messages(conversation_id, timestamp);
`;

async function main() {
  const pool = new Pool({ connectionString: DATABASE_URL });
  try {
    await pool.query(schema);
    console.log("Database schema created successfully.");
  } catch (err) {
    console.error("Schema creation failed:", err.message);
    process.exit(1);
  } finally {
    await pool.end();
  }
}

main();
