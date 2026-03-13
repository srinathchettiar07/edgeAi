/**
 * Cloud Sync Server for the Edge AI device.
 *
 * Accepts conversations and messages from devices,
 * de-duplicates by (device_id, local_id), and stores
 * everything in PostgreSQL.
 *
 * Endpoints:
 *   POST /sync/conversations  — upsert conversation metadata
 *   POST /sync/messages       — upsert message batches
 *   GET  /health              — liveness check
 */

const express = require("express");
const { Pool } = require("pg");

const app = express();
app.use(express.json({ limit: "5mb" }));

const PORT = process.env.PORT || 3000;
const DATABASE_URL =
  process.env.DATABASE_URL || "postgresql://postgres:postgres@localhost:5432/edgeai_sync";

const pool = new Pool({ connectionString: DATABASE_URL });

// -----------------------------------------------------------------
// Health
// -----------------------------------------------------------------
app.get("/health", (_req, res) => {
  res.json({ status: "ok" });
});

// -----------------------------------------------------------------
// POST /sync/conversations
// -----------------------------------------------------------------
app.post("/sync/conversations", async (req, res) => {
  const { device_id, conversations } = req.body;

  if (!device_id || !Array.isArray(conversations)) {
    return res.status(400).json({ error: "device_id and conversations[] required" });
  }

  const client = await pool.connect();
  try {
    await client.query("BEGIN");

    // Upsert device record
    await client.query(
      `INSERT INTO devices (id) VALUES ($1)
       ON CONFLICT (id) DO UPDATE SET last_sync = NOW()`,
      [device_id]
    );

    // Upsert each conversation
    for (const c of conversations) {
      await client.query(
        `INSERT INTO conversations (device_id, local_id, title, summary, created_at)
         VALUES ($1, $2, $3, $4, $5)
         ON CONFLICT (device_id, local_id)
         DO UPDATE SET title = EXCLUDED.title,
                       summary = EXCLUDED.summary`,
        [device_id, c.local_id, c.title, c.summary || "", c.created_at]
      );
    }

    await client.query("COMMIT");
    res.json({ synced: conversations.length });
  } catch (err) {
    await client.query("ROLLBACK");
    console.error("Conversation sync error:", err.message);
    res.status(500).json({ error: "Internal server error" });
  } finally {
    client.release();
  }
});

// -----------------------------------------------------------------
// POST /sync/messages
// -----------------------------------------------------------------
app.post("/sync/messages", async (req, res) => {
  const { device_id, conversation_local_id, messages } = req.body;

  if (!device_id || conversation_local_id == null || !Array.isArray(messages)) {
    return res
      .status(400)
      .json({ error: "device_id, conversation_local_id, and messages[] required" });
  }

  const client = await pool.connect();
  try {
    await client.query("BEGIN");

    // Resolve the server-side conversation id
    const convRes = await client.query(
      `SELECT id FROM conversations WHERE device_id = $1 AND local_id = $2`,
      [device_id, conversation_local_id]
    );

    if (convRes.rows.length === 0) {
      await client.query("ROLLBACK");
      return res
        .status(404)
        .json({ error: "Conversation not found — sync conversations first" });
    }

    const conversationId = convRes.rows[0].id;

    // Upsert messages (skip duplicates via unique constraint)
    for (const m of messages) {
      await client.query(
        `INSERT INTO messages (conversation_id, device_id, local_id, role, content, timestamp)
         VALUES ($1, $2, $3, $4, $5, $6)
         ON CONFLICT (device_id, local_id) DO NOTHING`,
        [conversationId, device_id, m.local_id, m.role, m.content, m.timestamp]
      );
    }

    await client.query("COMMIT");
    res.json({ synced: messages.length });
  } catch (err) {
    await client.query("ROLLBACK");
    console.error("Message sync error:", err.message);
    res.status(500).json({ error: "Internal server error" });
  } finally {
    client.release();
  }
});

// -----------------------------------------------------------------
// Start
// -----------------------------------------------------------------
app.listen(PORT, () => {
  console.log(`Sync server listening on port ${PORT}`);
});
