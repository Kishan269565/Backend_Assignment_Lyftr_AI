import hmac
import hashlib
import json
import pytest
from fastapi.testclient import TestClient
import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

from main import app
from config import settings

# Set test secret
settings.WEBHOOK_SECRET = "testsecret"

client = TestClient(app)


def compute_signature(body: str, secret: str = "testsecret") -> str:
    return hmac.new(
        secret.encode(),
        body.encode(),
        hashlib.sha256
    ).hexdigest()


def test_webhook_invalid_signature():
    body = json.dumps({
        "message_id": "test1",
        "from": "+919876543210",
        "to": "+14155550100",
        "ts": "2025-01-15T10:00:00Z",
        "text": "Hello"
    })
    
    response = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Signature": "invalid"
        }
    )
    
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid signature"


def test_webhook_valid_insert():
    body = json.dumps({
        "message_id": "test2",
        "from": "+919876543210",
        "to": "+14155550100",
        "ts": "2025-01-15T10:00:00Z",
        "text": "Hello World"
    })
    
    signature = compute_signature(body)
    
    response = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Signature": signature
        }
    )
    
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_webhook_duplicate():
    body = json.dumps({
        "message_id": "test3",
        "from": "+919876543210",
        "to": "+14155550100",
        "ts": "2025-01-15T10:00:00Z",
        "text": "Duplicate test"
    })
    
    signature = compute_signature(body)
    
    # First insert
    response1 = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Signature": signature
        }
    )
    assert response1.status_code == 200
    
    # Duplicate insert
    response2 = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Signature": signature
        }
    )
    assert response2.status_code == 200
    assert response2.json() == {"status": "ok"}


def test_webhook_invalid_e164():
    body = json.dumps({
        "message_id": "test4",
        "from": "invalid",
        "to": "+14155550100",
        "ts": "2025-01-15T10:00:00Z",
        "text": "Test"
    })
    
    signature = compute_signature(body)
    
    response = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Signature": signature
        }
    )
    
    assert response.status_code == 422


def test_webhook_invalid_timestamp():
    body = json.dumps({
        "message_id": "test5",
        "from": "+919876543210",
        "to": "+14155550100",
        "ts": "2025-01-15T10:00:00",  # Missing Z
        "text": "Test"
    })
    
    signature = compute_signature(body)
    
    response = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Signature": signature
        }
    )
    
    assert response.status_code == 422
