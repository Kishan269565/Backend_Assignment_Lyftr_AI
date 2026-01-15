import hmac
import hashlib
import json
import pytest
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


def test_messages_basic_list():
    # Insert some test messages
    insert_test_message("msg1", "+919876543210", "2025-01-15T09:00:00Z", "First")
    insert_test_message("msg2", "+919876543210", "2025-01-15T10:00:00Z", "Second")
    
    response = client.get("/messages")
    assert response.status_code == 200
    data = response.json()
    assert "data" in data
    assert "total" in data
    assert "limit" in data
    assert "offset" in data


def test_messages_pagination():
    # Insert messages
    for i in range(5):
        insert_test_message(
            f"page{i}",
            "+919876543210",
            f"2025-01-15T0{i}:00:00Z",
            f"Message {i}"
        )
    
    # Test limit
    response = client.get("/messages?limit=2&offset=0")
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) <= 2
    assert data["limit"] == 2
    assert data["offset"] == 0


def test_messages_filter_by_from():
    insert_test_message("from1", "+911111111111", "2025-01-15T10:00:00Z", "Test")
    insert_test_message("from2", "+912222222222", "2025-01-15T11:00:00Z", "Test")
    
    response = client.get("/messages?from=+911111111111")
    assert response.status_code == 200
    data = response.json()
    
    for msg in data["data"]:
        assert msg["from"] == "+911111111111"


def test_messages_filter_by_since():
    insert_test_message("since1", "+919876543210", "2025-01-15T08:00:00Z", "Early")
    insert_test_message("since2", "+919876543210", "2025-01-15T12:00:00Z", "Late")
    
    response = client.get("/messages?since=2025-01-15T10:00:00Z")
    assert response.status_code == 200
    data = response.json()
    
    for msg in data["data"]:
        assert msg["ts"] >= "2025-01-15T10:00:00Z"


def test_messages_search_text():
    insert_test_message("search1", "+919876543210", "2025-01-15T10:00:00Z", "Hello World")
    insert_test_message("search2", "+919876543210", "2025-01-15T11:00:00Z", "Goodbye")
    
    response = client.get("/messages?q=Hello")
    assert response.status_code == 200
    data = response.json()
    
    assert all("Hello" in msg.get("text", "").lower() or "hello" in msg.get("text", "").lower() 
               for msg in data["data"] if msg.get("text"))


def test_messages_ordering():
    insert_test_message("order1", "+919876543210", "2025-01-15T10:00:00Z", "Second")
    insert_test_message("order2", "+919876543210", "2025-01-15T09:00:00Z", "First")
    
    response = client.get("/messages")
    assert response.status_code == 200
    data = response.json()
    
    # Should be ordered by ts ASC
    if len(data["data"]) >= 2:
        for i in range(len(data["data"]) - 1):
            assert data["data"][i]["ts"] <= data["data"][i + 1]["ts"]
