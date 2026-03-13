"""
Cloud sync client for the offline LLM device.

Collects unsynced conversations and messages from SQLite,
uploads them to the remote server in batches, and marks
them as synced on success.  Designed for unreliable networks.
"""

from __future__ import annotations

import httpx
from dataclasses import dataclass, field

from database.queries import (
    get_unsynced_conversations,
    get_unsynced_messages,
    mark_messages_synced,
    get_sync_stats,
)

BATCH_SIZE = 50  # messages per request


@dataclass
class SyncResult:
    conversations_synced: int = 0
    messages_synced: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


class SyncClient:
    """Uploads local data to the cloud sync server."""

    def __init__(self, server_url: str, device_id: str, timeout: float = 30.0):
        self._server_url = server_url.rstrip("/")
        self._device_id = device_id
        self._timeout = timeout

    # ----------------------------------------------------------
    # Public API
    # ----------------------------------------------------------

    def sync_all(self) -> SyncResult:
        """Push every unsynced conversation + messages to the cloud."""
        result = SyncResult()
        conversations = get_unsynced_conversations()

        if not conversations:
            return result

        try:
            with httpx.Client(timeout=self._timeout) as http:
                # 1. Upload conversation metadata
                self._upload_conversations(http, conversations, result)

                # 2. Upload messages per conversation in batches
                for conv in conversations:
                    self._upload_messages(http, conv["id"], result)

        except httpx.ConnectError:
            result.errors.append("Could not reach sync server — device may be offline.")
        except httpx.TimeoutException:
            result.errors.append("Sync server request timed out.")
        except Exception as exc:
            result.errors.append(f"Unexpected sync error: {exc}")

        return result

    # ----------------------------------------------------------
    # Internals
    # ----------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "X-Device-Id": self._device_id,
        }

    def _upload_conversations(
        self, http: httpx.Client, conversations: list[dict], result: SyncResult
    ) -> None:
        payload = {
            "device_id": self._device_id,
            "conversations": [
                {
                    "local_id": c["id"],
                    "title": c["title"],
                    "summary": c.get("summary") or "",
                    "created_at": c["created_at"],
                }
                for c in conversations
            ],
        }
        resp = http.post(
            f"{self._server_url}/sync/conversations",
            json=payload,
            headers=self._headers(),
        )
        if resp.status_code == 200:
            result.conversations_synced += len(conversations)
        else:
            result.errors.append(
                f"Conversation upload failed ({resp.status_code}): {resp.text}"
            )

    def _upload_messages(
        self, http: httpx.Client, conversation_id: int, result: SyncResult
    ) -> None:
        messages = get_unsynced_messages(conversation_id)
        if not messages:
            return

        # Send in batches to avoid huge payloads
        for i in range(0, len(messages), BATCH_SIZE):
            batch = messages[i : i + BATCH_SIZE]
            payload = {
                "device_id": self._device_id,
                "conversation_local_id": conversation_id,
                "messages": [
                    {
                        "local_id": m["id"],
                        "role": m["role"],
                        "content": m["content"],
                        "timestamp": m["timestamp"],
                    }
                    for m in batch
                ],
            }
            resp = http.post(
                f"{self._server_url}/sync/messages",
                json=payload,
                headers=self._headers(),
            )
            if resp.status_code == 200:
                mark_messages_synced([m["id"] for m in batch])
                result.messages_synced += len(batch)
            else:
                result.errors.append(
                    f"Message batch upload failed for conv {conversation_id} "
                    f"({resp.status_code}): {resp.text}"
                )
                break  # stop this conversation on failure, try next
