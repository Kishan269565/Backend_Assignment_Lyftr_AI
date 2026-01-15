import hmac
import hashlib
import json
from fastapi.testclient import TestClient
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

from main import app
from config import settings

settings.WEBHOOK_SECRET = "testsecret"

client = TestClient(app)


def compute_signature(body: str) -> str:
    return hmac.new(
        "testsecret".encode(),
        body.encode(),
        hashlib.sha256
    ).hexdigest()


def insert_test_message(message_id: str, from_num: str, ts: str, text: str):
    body = json.dumps({
        "message_id": message_id,
        "from": from_num,
        "to": "+14155550100",
        "ts": ts,
        "text": text
    })
    signature = compute_signature(body)
    client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Signature": signature
        }
    )


def test_stats_basic():
    response = client.get("/stats")
    assert response.status_code == 200
    data = response.json()
    
    assert "total_messages" in data
    assert "senders_count" in data
    assert "messages_per_sender" in data
    assert "first_message_ts" in data
    assert "last_message_ts" in data


def test_stats_correctness():
    # Insert test messages
    insert_test_message("stats1", "+911111111111", "2025-01-15T09:00:00Z", "A")
    insert_test_message("stats2", "+911111111111", "2025-01-15T10:00:00Z", "B")
    insert_test_message("stats3", "+912222222222", "2025-01-15T11:00:00Z", "C")
    
    response = client.get("/stats")
    assert response.status_code == 200
    data = response.json()
    
    # Verify counts
    assert data["total_messages"] >= 3
    assert data["senders_count"] >= 2
    
    # Verify messages_per_sender is a list
    assert isinstance(data["messages_per_sender"], list)
    
    # Verify timestamps
    if data["total_messages"] > 0:
        assert data["first_message_ts"] is not None
        assert data["last_message_ts"] is not None


def test_stats_messages_per_sender():
    # Clear and insert specific messages
    insert_test_message("sender1", "+913333333333", "2025-01-15T10:00:00Z", "Test")
    insert_test_message("sender2", "+913333333333", "2025-01-15T11:00:00Z", "Test")
    insert_test_message("sender3", "+914444444444", "2025-01-15T12:00:00Z", "Test")
    
    response = client.get("/stats")
    assert response.status_code == 200
    data = response.json()
    
    # Check that messages_per_sender is sorted by count descending
    if len(data["messages_per_sender"]) > 1:
        for i in range(len(data["messages_per_sender"]) - 1):
            assert data["messages_per_sender"][i]["count"] >= data["messages_per_sender"][i + 1]["count"]
