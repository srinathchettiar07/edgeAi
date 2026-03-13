/**
 * API client for the local FastAPI backend.
 *
 * On Android emulator use 10.0.2.2 (maps to host localhost).
 * On physical device over USB / same WiFi, use the machine's LAN IP.
 * On iOS simulator, localhost works directly.
 */

import {Platform} from 'react-native';

const HOST = Platform.select({
  android: '10.0.2.2',
  ios: 'localhost',
});
const BASE = `http://${HOST}:8000`;

// ----------------------------------------------------------------
// Chat
// ----------------------------------------------------------------

/**
 * Send a message (non-streaming) and return the JSON response.
 * { conversation_id, response }
 */
export async function sendMessage(message, conversationId = null) {
  const body = {
    message,
    stream: false,
  };
  if (conversationId != null) {
    body.conversation_id = conversationId;
  }

  const res = await fetch(`${BASE}/chat`, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    throw new Error(`Chat request failed (${res.status})`);
  }
  return res.json();
}

/**
 * Send a message with SSE streaming via XMLHttpRequest.
 * Calls `onToken(token, conversationId)` for each token.
 * Calls `onDone(fullText, conversationId)` when complete.
 */
export function sendMessageStreaming(
  message,
  conversationId = null,
  {onToken, onDone},
) {
  return new Promise((resolve, reject) => {
    const body = {
      message,
      stream: true,
    };
    if (conversationId != null) {
      body.conversation_id = conversationId;
    }

    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${BASE}/chat`);
    xhr.setRequestHeader('Content-Type', 'application/json');

    let lastIndex = 0;
    let fullText = '';
    let convId = conversationId;

    xhr.onprogress = () => {
      const newData = xhr.responseText.substring(lastIndex);
      lastIndex = xhr.responseText.length;

      const lines = newData.split('\n');
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed.startsWith('data: ')) continue;
        const payload = trimmed.slice(6);

        if (payload === '[DONE]') {
          onDone?.(fullText, convId);
          resolve();
          return;
        }

        try {
          const parsed = JSON.parse(payload);
          if (parsed.conversation_id) convId = parsed.conversation_id;
          if (parsed.token) {
            fullText += parsed.token;
            onToken?.(parsed.token, convId);
          }
        } catch {
          // skip malformed chunks
        }
      }
    };

    xhr.onloadend = () => {
      if (xhr.status >= 400) {
        reject(new Error(`Chat request failed (${xhr.status})`));
        return;
      }
      onDone?.(fullText, convId);
      resolve();
    };

    xhr.onerror = () => {
      reject(new Error('Network error — is the backend running?'));
    };

    xhr.send(JSON.stringify(body));
  });
}

// ----------------------------------------------------------------
// Conversations
// ----------------------------------------------------------------

export async function fetchConversations() {
  const res = await fetch(`${BASE}/conversations`);
  if (!res.ok) throw new Error(`Failed to fetch conversations (${res.status})`);
  return res.json();
}

export async function fetchMessages(conversationId) {
  const res = await fetch(`${BASE}/conversations/${conversationId}/messages`);
  if (!res.ok) throw new Error(`Failed to fetch messages (${res.status})`);
  return res.json();
}

// ----------------------------------------------------------------
// Sync
// ----------------------------------------------------------------

export async function triggerSync() {
  const res = await fetch(`${BASE}/sync`, {method: 'POST'});
  if (!res.ok) throw new Error(`Sync failed (${res.status})`);
  return res.json();
}

export async function fetchSyncStatus() {
  const res = await fetch(`${BASE}/sync/status`);
  if (!res.ok) throw new Error(`Sync status failed (${res.status})`);
  return res.json();
}

// ----------------------------------------------------------------
// Health
// ----------------------------------------------------------------

export async function checkHealth() {
  const res = await fetch(`${BASE}/health`);
  return res.ok;
}
