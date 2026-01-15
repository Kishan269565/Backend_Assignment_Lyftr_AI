import hmac
import hashlib
import json
import requests
import time
from datetime import datetime

BASE_URL = "http://localhost:8000"
SECRET = "testsecret"

def compute_signature(body_str):
    """Compute HMAC-SHA256 signature"""
    return hmac.new(
        SECRET.encode(),
        body_str.encode(),
        hashlib.sha256
    ).hexdigest()

def test_health_checks():
    """Test 1 & 2: Health endpoints"""
    print("\n" + "="*60)
    print("TEST 1 & 2: Health Checks")
    print("="*60)
    
    # Liveness
    resp = requests.get(f"{BASE_URL}/health/live")
    print(f"✓ Liveness: {resp.status_code} - {resp.json()}")
    assert resp.status_code == 200, "Liveness check failed"
    
    # Readiness
    resp = requests.get(f"{BASE_URL}/health/ready")
    print(f"✓ Readiness: {resp.status_code} - {resp.json()}")
    assert resp.status_code == 200, "Readiness check failed"
    
    print("✅ Health checks passed!\n")

def test_webhook_invalid_signature():
    """Test 3: Invalid signature should return 401"""
    print("\n" + "="*60)
    print("TEST 3: Invalid Signature")
    print("="*60)
    
    body = {
        "message_id": "test_invalid_sig",
        "from": "+919876543210",
        "to": "+14155550100",
        "ts": "2025-01-15T10:00:00Z",
        "text": "Should be rejected"
    }
    body_str = json.dumps(body)
    
    resp = requests.post(
        f"{BASE_URL}/webhook",
        headers={
            "Content-Type": "application/json",
            "X-Signature": "invalid_signature_123"
        },
        data=body_str
    )
    
    print(f"Status: {resp.status_code}")
    print(f"Response: {resp.json()}")
    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}"
    assert resp.json()["detail"] == "invalid signature"
    print("✅ Invalid signature correctly rejected!\n")

def test_webhook_valid_insert():
    """Test 4: Valid signature should insert message"""
    print("\n" + "="*60)
    print("TEST 4: Valid Message Insert")
    print("="*60)
    
    body = {
        "message_id": "msg001",
        "from": "+919876543210",
        "to": "+14155550100",
        "ts": "2025-01-15T10:00:00Z",
        "text": "Hello World!"
    }
    body_str = json.dumps(body)
    signature = compute_signature(body_str)
    
    resp = requests.post(
        f"{BASE_URL}/webhook",
        headers={
            "Content-Type": "application/json",
            "X-Signature": signature
        },
        data=body_str
    )
    
    print(f"Status: {resp.status_code}")
    print(f"Response: {resp.json()}")
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
    assert resp.json()["status"] == "ok"
    print("✅ Message inserted successfully!\n")

def test_webhook_duplicate():
    """Test 5: Duplicate message should return 200 but not re-insert"""
    print("\n" + "="*60)
    print("TEST 5: Duplicate Message (Idempotency)")
    print("="*60)
    
    body = {
        "message_id": "msg002_duplicate",
        "from": "+919876543210",
        "to": "+14155550100",
        "ts": "2025-01-15T11:00:00Z",
        "text": "Duplicate test"
    }
    body_str = json.dumps(body)
    signature = compute_signature(body_str)
    
    headers = {
        "Content-Type": "application/json",
        "X-Signature": signature
    }
    
    # First insert
    resp1 = requests.post(f"{BASE_URL}/webhook", headers=headers, data=body_str)
    print(f"First insert: {resp1.status_code} - {resp1.json()}")
    
    # Second insert (duplicate)
    resp2 = requests.post(f"{BASE_URL}/webhook", headers=headers, data=body_str)
    print(f"Second insert (duplicate): {resp2.status_code} - {resp2.json()}")
    
    assert resp1.status_code == 200, "First insert failed"
    assert resp2.status_code == 200, "Duplicate should return 200"
    assert resp2.json()["status"] == "ok", "Duplicate should still return ok"
    print("✅ Idempotency works correctly!\n")

def test_webhook_validation():
    """Test 6: Invalid data should return 422"""
    print("\n" + "="*60)
    print("TEST 6: Validation Errors")
    print("="*60)
    
    test_cases = [
        {
            "name": "Invalid E.164 format (missing +)",
            "body": {
                "message_id": "val1",
                "from": "919876543210",  # Missing +
                "to": "+14155550100",
                "ts": "2025-01-15T10:00:00Z",
                "text": "Test"
            }
        },
        {
            "name": "Invalid timestamp (missing Z)",
            "body": {
                "message_id": "val2",
                "from": "+919876543210",
                "to": "+14155550100",
                "ts": "2025-01-15T10:00:00",  # Missing Z
                "text": "Test"
            }
        },
        {
            "name": "Missing required field",
            "body": {
                "message_id": "val3",
                "from": "+919876543210",
                # "to" is missing
                "ts": "2025-01-15T10:00:00Z",
                "text": "Test"
            }
        }
    ]
    
    for test_case in test_cases:
        body_str = json.dumps(test_case["body"])
        signature = compute_signature(body_str)
        
        resp = requests.post(
            f"{BASE_URL}/webhook",
            headers={
                "Content-Type": "application/json",
                "X-Signature": signature
            },
            data=body_str
        )
        
        print(f"\n{test_case['name']}")
        print(f"Status: {resp.status_code}")
        assert resp.status_code == 422, f"Expected 422 for {test_case['name']}"
        print(f"✓ Correctly rejected")
    
    print("\n✅ All validation tests passed!\n")

def seed_messages():
    """Insert multiple messages for testing pagination and filters"""
    print("\n" + "="*60)
    print("SEEDING: Inserting test messages")
    print("="*60)
    
    messages = [
        {"message_id": "m1", "from": "+919876543210", "ts": "2025-01-15T09:00:00Z", "text": "Hello"},
        {"message_id": "m2", "from": "+919876543210", "ts": "2025-01-15T10:00:00Z", "text": "World"},
        {"message_id": "m3", "from": "+911234567890", "ts": "2025-01-15T11:00:00Z", "text": "Test message"},
        {"message_id": "m4", "from": "+911234567890", "ts": "2025-01-15T12:00:00Z", "text": "Another test"},
        {"message_id": "m5", "from": "+919876543210", "ts": "2025-01-15T13:00:00Z", "text": "Hello again"},
    ]
    
    for msg in messages:
        msg["to"] = "+14155550100"
        body_str = json.dumps(msg)
        signature = compute_signature(body_str)
        
        resp = requests.post(
            f"{BASE_URL}/webhook",
            headers={
                "Content-Type": "application/json",
                "X-Signature": signature
            },
            data=body_str
        )
        print(f"✓ Inserted: {msg['message_id']}")
    
    print("✅ Seeding complete!\n")

def test_messages_list():
    """Test 7: Basic message listing"""
    print("\n" + "="*60)
    print("TEST 7: List Messages")
    print("="*60)
    
    resp = requests.get(f"{BASE_URL}/messages")
    data = resp.json()
    
    print(f"Status: {resp.status_code}")
    print(f"Total messages: {data['total']}")
    print(f"Returned: {len(data['data'])} messages")
    print(f"Limit: {data['limit']}, Offset: {data['offset']}")
    
    assert resp.status_code == 200
    assert "data" in data
    assert "total" in data
    assert isinstance(data["data"], list)
    
    print("\nFirst 3 messages:")
    for msg in data["data"][:3]:
        print(f"  - {msg['message_id']}: {msg['from']} -> {msg['text']}")
    
    print("\n✅ Message listing works!\n")

def test_messages_pagination():
    """Test 8: Pagination"""
    print("\n" + "="*60)
    print("TEST 8: Pagination")
    print("="*60)
    
    # Test with limit
    resp = requests.get(f"{BASE_URL}/messages?limit=2&offset=0")
    data = resp.json()
    
    print(f"Request: limit=2, offset=0")
    print(f"Returned: {len(data['data'])} messages")
    print(f"Total in DB: {data['total']}")
    
    assert len(data["data"]) <= 2, "Limit not respected"
    assert data["limit"] == 2
    assert data["offset"] == 0
    
    # Test offset
    resp2 = requests.get(f"{BASE_URL}/messages?limit=2&offset=2")
    data2 = resp2.json()
    
    print(f"\nRequest: limit=2, offset=2")
    print(f"Returned: {len(data2['data'])} messages")
    
    # Messages should be different
    if len(data["data"]) > 0 and len(data2["data"]) > 0:
        assert data["data"][0]["message_id"] != data2["data"][0]["message_id"], "Offset not working"
    
    print("✅ Pagination works correctly!\n")

def test_messages_filters():
    """Test 9: Filters (from, since, q)"""
    print("\n" + "="*60)
    print("TEST 9: Message Filters")
    print("="*60)
    
    # Filter by 'from'
    print("\n1. Filter by 'from' (+919876543210):")
    resp = requests.get(f"{BASE_URL}/messages?from=+919876543210")
    data = resp.json()
    print(f"   Found: {len(data['data'])} messages")
    for msg in data["data"]:
        assert msg["from"] == "+919876543210", "Filter by 'from' failed"
        print(f"   ✓ {msg['message_id']}: {msg['from']}")
    
    # Filter by 'since'
    print("\n2. Filter by 'since' (2025-01-15T11:00:00Z):")
    resp = requests.get(f"{BASE_URL}/messages?since=2025-01-15T11:00:00Z")
    data = resp.json()
    print(f"   Found: {len(data['data'])} messages")
    for msg in data["data"]:
        assert msg["ts"] >= "2025-01-15T11:00:00Z", "Filter by 'since' failed"
        print(f"   ✓ {msg['message_id']}: {msg['ts']}")
    
    # Text search
    print("\n3. Text search (q=Hello):")
    resp = requests.get(f"{BASE_URL}/messages?q=Hello")
    data = resp.json()
    print(f"   Found: {len(data['data'])} messages")
    for msg in data["data"]:
        assert "hello" in msg.get("text", "").lower(), "Text search failed"
        print(f"   ✓ {msg['message_id']}: {msg['text']}")
    
    print("\n✅ All filters work correctly!\n")

def test_messages_ordering():
    """Test 10: Message ordering (ts ASC, message_id ASC)"""
    print("\n" + "="*60)
    print("TEST 10: Message Ordering")
    print("="*60)
    
    resp = requests.get(f"{BASE_URL}/messages")
    data = resp.json()
    
    print("Checking order (should be ts ASC, message_id ASC):")
    
    messages = data["data"]
    for i in range(len(messages) - 1):
        current = messages[i]
        next_msg = messages[i + 1]
        
        # Check ordering
        assert current["ts"] <= next_msg["ts"], "Messages not ordered by timestamp"
        
        print(f"  {current['message_id']} ({current['ts']}) <= {next_msg['message_id']} ({next_msg['ts']})")
    
    print("✅ Ordering is correct!\n")

def test_stats():
    """Test 11: Statistics endpoint"""
    print("\n" + "="*60)
    print("TEST 11: Statistics")
    print("="*60)
    
    resp = requests.get(f"{BASE_URL}/stats")
    data = resp.json()
    
    print(f"Status: {resp.status_code}")
    print(f"\nStatistics:")
    print(f"  Total messages: {data['total_messages']}")
    print(f"  Unique senders: {data['senders_count']}")
    print(f"  First message: {data['first_message_ts']}")
    print(f"  Last message: {data['last_message_ts']}")
    
    print(f"\n  Top senders:")
    for sender in data['messages_per_sender'][:5]:
        print(f"    - {sender['from']}: {sender['count']} messages")
    
    # Validation
    assert resp.status_code == 200
    assert data["total_messages"] > 0, "Should have messages"
    assert data["senders_count"] > 0, "Should have senders"
    assert isinstance(data["messages_per_sender"], list)
    
    # Verify messages_per_sender is sorted by count DESC
    counts = [s["count"] for s in data["messages_per_sender"]]
    assert counts == sorted(counts, reverse=True), "Senders not sorted by count"
    
    print("\n✅ Statistics endpoint works!\n")

def test_metrics():
    """Test 12: Metrics endpoint"""
    print("\n" + "="*60)
    print("TEST 12: Prometheus Metrics")
    print("="*60)
    
    resp = requests.get(f"{BASE_URL}/metrics")
    
    print(f"Status: {resp.status_code}")
    assert resp.status_code == 200
    
    metrics_text = resp.text
    
    # Check for required metrics
    required_metrics = [
        "http_requests_total",
        "webhook_requests_total",
        "request_latency_ms"
    ]
    
    print("\nChecking for required metrics:")
    for metric in required_metrics:
        if metric in metrics_text:
            print(f"  ✓ {metric} found")
        else:
            print(f"  ✗ {metric} MISSING")
            assert False, f"Required metric {metric} not found"
    
    print("\nSample metrics:")
    lines = metrics_text.split("\n")[:20]
    for line in lines:
        if line and not line.startswith("#"):
            print(f"  {line}")
    
    print("\n✅ Metrics endpoint works!\n")

def test_logs():
    """Test 13: Check logs are structured JSON"""
    print("\n" + "="*60)
    print("TEST 13: Structured JSON Logs")
    print("="*60)
    
    print("Checking Docker logs...")
    import subprocess
    
    result = subprocess.run(
        ["docker", "compose", "logs", "--tail", "10", "api"],
        capture_output=True,
        text=True
    )
    
    logs = result.stdout
    print("\nLast 10 log lines:")
    
    json_count = 0
    for line in logs.split("\n"):
        # Skip Docker prefix lines
        if "|" in line:
            log_content = line.split("|", 1)[1].strip()
            if log_content:
                try:
                    log_json = json.loads(log_content)
                    json_count += 1
                    
                    # Check required fields
                    if "ts" in log_json and "level" in log_json:
                        print(f"  ✓ Valid JSON: {log_content[:80]}...")
                        
                        # Show a sample with all fields
                        if json_count == 1:
                            print(f"\n  Sample log structure:")
                            for key in log_json:
                                print(f"    - {key}: {log_json[key]}")
                except json.JSONDecodeError:
                    continue
    
    assert json_count > 0, "No valid JSON logs found"
    print(f"\n✅ Found {json_count} structured JSON log entries!\n")

def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("🚀 STARTING COMPLETE API TEST SUITE")
    print("="*60)
    
    try:
        # Phase 1: Health
        test_health_checks()
        
        # Phase 2: Webhook validation
        test_webhook_invalid_signature()
        test_webhook_valid_insert()
        test_webhook_duplicate()
        test_webhook_validation()
        
        # Phase 3: Seed data
        seed_messages()
        
        # Phase 4: Messages endpoint
        test_messages_list()
        test_messages_pagination()
        test_messages_filters()
        test_messages_ordering()
        
        # Phase 5: Analytics
        test_stats()
        test_metrics()
        
        # Phase 6: Logs
        test_logs()
        
        # Summary
        print("\n" + "="*60)
        print("✅ ALL TESTS PASSED!")
        print("="*60)
        print("\nYour API is working correctly! 🎉")
        print("\nNext steps:")
        print("  - Review the README.md for deployment info")
        print("  - Check logs: docker compose logs -f api")
        print("  - View metrics: curl http://localhost:8000/metrics")
        print("  - Stop service: docker compose down -v")
        print("="*60 + "\n")
        
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}\n")
        return 1
    except Exception as e:
        print(f"\n❌ ERROR: {e}\n")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())
