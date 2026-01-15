import sqlite3
from datetime import datetime
from typing import Optional, List, Tuple, Dict, Any
from contextlib import contextmanager

from config import settings


class Database:
    def __init__(self):
        self.db_path = settings.DATABASE_URL.replace("sqlite:///", "")
    
    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    
    def init_db(self):
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    from_msisdn TEXT NOT NULL,
                    to_msisdn TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    text TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            conn.commit()
    
    def check_health(self) -> bool:
        try:
            with self.get_connection() as conn:
                conn.execute("SELECT 1")
                return True
        except Exception:
            return False
    
    def insert_message(
        self,
        message_id: str,
        from_msisdn: str,
        to_msisdn: str,
        ts: str,
        text: Optional[str]
    ) -> bool:
        """
        Insert a message. Returns True if it was a duplicate, False if newly created.
        """
        created_at = datetime.utcnow().isoformat() + "Z"
        
        with self.get_connection() as conn:
            # Check if message already exists
            cursor = conn.execute(
                "SELECT message_id FROM messages WHERE message_id = ?",
                (message_id,)
            )
            existing = cursor.fetchone()
            
            if existing:
                return True  # Duplicate
            
            # Insert new message
            conn.execute(
                """
                INSERT INTO messages (message_id, from_msisdn, to_msisdn, ts, text, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (message_id, from_msisdn, to_msisdn, ts, text, created_at)
            )
            return False  # Newly created
    
    def get_messages(
        self,
        limit: int,
        offset: int,
        from_msisdn: Optional[str] = None,
        since: Optional[str] = None,
        search_text: Optional[str] = None
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        Get messages with pagination and filters.
        Returns (data, total_count)
        """
        # Build WHERE clause
        conditions = []
        params = []
        
        if from_msisdn:
            conditions.append("from_msisdn = ?")
            params.append(from_msisdn)
        
        if since:
            conditions.append("ts >= ?")
            params.append(since)
        
        if search_text:
            conditions.append("text LIKE ?")
            params.append(f"%{search_text}%")
        
        where_clause = " AND ".join(conditions) if conditions else "1=1"
        
        with self.get_connection() as conn:
            # Get total count
            count_query = f"SELECT COUNT(*) as total FROM messages WHERE {where_clause}"
            cursor = conn.execute(count_query, params)
            total = cursor.fetchone()["total"]
            
            # Get paginated data
            data_query = f"""
                SELECT message_id, from_msisdn as 'from', to_msisdn as 'to', ts, text
                FROM messages
                WHERE {where_clause}
                ORDER BY ts ASC, message_id ASC
                LIMIT ? OFFSET ?
            """
            cursor = conn.execute(data_query, params + [limit, offset])
            
            rows = cursor.fetchall()
            data = [dict(row) for row in rows]
            
            return data, total
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get message statistics.
        """
        with self.get_connection() as conn:
            # Total messages
            cursor = conn.execute("SELECT COUNT(*) as total FROM messages")
            total_messages = cursor.fetchone()["total"]
            
            # Unique senders count
            cursor = conn.execute("SELECT COUNT(DISTINCT from_msisdn) as count FROM messages")
            senders_count = cursor.fetchone()["count"]
            
            # Messages per sender (top 10)
            cursor = conn.execute("""
                SELECT from_msisdn as 'from', COUNT(*) as count
                FROM messages
                GROUP BY from_msisdn
                ORDER BY count DESC
                LIMIT 10
            """)
            messages_per_sender = [dict(row) for row in cursor.fetchall()]
            
            # First and last message timestamps
            cursor = conn.execute("SELECT MIN(ts) as first, MAX(ts) as last FROM messages")
            result = cursor.fetchone()
            first_message_ts = result["first"]
            last_message_ts = result["last"]
            
            return {
                "total_messages": total_messages,
                "senders_count": senders_count,
                "messages_per_sender": messages_per_sender,
                "first_message_ts": first_message_ts,
                "last_message_ts": last_message_ts
            }
