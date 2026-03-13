"""Sync API routes — trigger cloud upload from the device."""

from __future__ import annotations

import os

from fastapi import APIRouter

from sync.sync_client import SyncClient
from database.queries import get_sync_stats

router = APIRouter(prefix="/sync", tags=["sync"])

CLOUD_URL = os.environ.get("SYNC_SERVER_URL", "http://localhost:3000")
DEVICE_ID = os.environ.get("DEVICE_ID", "device-001")


@router.post("")
async def trigger_sync():
    """
    Called when the user presses the Sync button.

    Collects all unsynced conversations/messages, uploads them
    to the cloud server, and returns a summary.
    """
    client = SyncClient(server_url=CLOUD_URL, device_id=DEVICE_ID)
    result = client.sync_all()

    return {
        "success": result.ok,
        "conversations_synced": result.conversations_synced,
        "messages_synced": result.messages_synced,
        "errors": result.errors,
    }


@router.get("/status")
async def sync_status():
    """Return how many messages are synced vs pending."""
    return get_sync_stats()
