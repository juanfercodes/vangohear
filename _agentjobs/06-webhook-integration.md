# 06 - Webhook Integration

## Overview
Real-time webhook integration for n8n, Make (Integromat), and custom automation platforms.

## Webhook Client Implementation

```python
# src/vangohear/webhooks/client.py
import asyncio
import httpx
import json
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)

class WebhookEvent(Enum):
    """Webhook event types"""
    SESSION_START = "session.start"
    SEGMENT_NEW = "segment.new"
    SESSION_END = "session.end"
    ERROR = "error"

@dataclass
class WebhookPayload:
    """Standard webhook payload structure"""
    event: str
    timestamp: str
    session_id: str
    data: Dict[str, Any]
    
    def to_json(self) -> str:
        """Convert to JSON string"""
        return json.dumps(asdict(self), ensure_ascii=False)

class WebhookClient:
    """Async webhook client with retry logic"""
    
    def __init__(self, 
                 webhook_url: str,
                 headers: Optional[Dict[str, str]] = None,
                 retry_count: int = 3,
                 timeout: float = 5.0):
        """
        Initialize webhook client
        
        Args:
            webhook_url: Target webhook URL
            headers: Optional custom headers
            retry_count: Number of retry attempts
            timeout: Request timeout in seconds
        """
        self.webhook_url = webhook_url
        self.headers = headers or {}
        self.retry_count = retry_count
        self.timeout = timeout
        
        # Default headers
        self.headers.setdefault("Content-Type", "application/json")
        self.headers.setdefault("User-Agent", "vangohear/0.1.0")
        
        # Statistics
        self.stats = {
            "sent": 0,
            "failed": 0,
            "retries": 0
        }
        
    async def send_event(self, 
                        event: WebhookEvent,
                        session_id: str,
                        data: Dict[str, Any]) -> bool:
        """
        Send webhook event with retry logic
        
        Returns:
            bool: True if successful, False otherwise
        """
        payload = WebhookPayload(
            event=event.value,
            timestamp=datetime.now().isoformat(),
            session_id=session_id,
            data=data
        )
        
        async with httpx.AsyncClient() as client:
            for attempt in range(self.retry_count):
                try:
                    response = await client.post(
                        self.webhook_url,
                        content=payload.to_json(),
                        headers=self.headers,
                        timeout=self.timeout
                    )
                    
                    if response.status_code in [200, 201, 202, 204]:
                        self.stats["sent"] += 1
                        logger.debug(f"Webhook sent: {event.value}")
                        return True
                    
                    logger.warning(f"Webhook failed with status {response.status_code}")
                    
                except httpx.TimeoutException:
                    logger.warning(f"Webhook timeout (attempt {attempt + 1}/{self.retry_count})")
                except Exception as e:
                    logger.error(f"Webhook error: {e}")
                
                if attempt < self.retry_count - 1:
                    self.stats["retries"] += 1
                    await asyncio.sleep(2 ** attempt)  # Exponential backoff
            
        self.stats["failed"] += 1
        return False
    
    async def send_segment(self, segment: Dict[str, Any]) -> bool:
        """Send new segment webhook"""
        return await self.send_event(
            WebhookEvent.SEGMENT_NEW,
            segment.get("session_id", "unknown"),
            {"segment": segment}
        )
    
    async def send_session_start(self, session_metadata: Dict[str, Any]) -> bool:
        """Send session start webhook"""
        return await self.send_event(
            WebhookEvent.SESSION_START,
            session_metadata.get("id", "unknown"),
            {"metadata": session_metadata}
        )
    
    async def send_session_end(self, 
                               session_id: str,
                               summary: Dict[str, Any]) -> bool:
        """Send session end webhook"""
        return await self.send_event(
            WebhookEvent.SESSION_END,
            session_id,
            {"summary": summary}
        )
    
    def get_stats(self) -> Dict[str, int]:
        """Get webhook statistics"""
        return self.stats.copy()
```

## Webhook Manager

```python
# src/vangohear/webhooks/manager.py
import asyncio
from typing import Optional, List, Dict, Any
from collections import deque
import logging

from .client import WebhookClient, WebhookEvent

logger = logging.getLogger(__name__)

class WebhookManager:
    """Manage multiple webhook endpoints and queuing"""
    
    def __init__(self, max_queue_size: int = 1000):
        self.clients: List[WebhookClient] = []
        self.queue = deque(maxlen=max_queue_size)
        self.processing = False
        self.session_id: Optional[str] = None
        
    def add_webhook(self, 
                   webhook_url: str,
                   headers: Optional[Dict[str, str]] = None) -> None:
        """Add webhook endpoint"""
        client = WebhookClient(webhook_url, headers)
        self.clients.append(client)
        logger.info(f"Added webhook: {webhook_url}")
    
    async def start_session(self, session_metadata: Dict[str, Any]) -> None:
        """Initialize webhook session"""
        self.session_id = session_metadata.get("id")
        self.processing = True
        
        # Send session start to all webhooks
        tasks = [
            client.send_session_start(session_metadata)
            for client in self.clients
        ]
        await asyncio.gather(*tasks, return_exceptions=True)
        
        # Start queue processor
        asyncio.create_task(self._process_queue())
    
    async def queue_segment(self, segment: Dict[str, Any]) -> None:
        """Queue segment for webhook delivery"""
        if not self.processing:
            return
        
        segment["session_id"] = self.session_id
        self.queue.append(("segment", segment))
    
    async def end_session(self, summary: Dict[str, Any]) -> None:
        """End webhook session"""
        self.processing = False
        
        # Wait for queue to empty
        while self.queue:
            await asyncio.sleep(0.1)
        
        # Send session end to all webhooks
        tasks = [
            client.send_session_end(self.session_id, summary)
            for client in self.clients
        ]
        await asyncio.gather(*tasks, return_exceptions=True)
        
        # Log statistics
        for i, client in enumerate(self.clients):
            stats = client.get_stats()
            logger.info(f"Webhook {i+1} stats: {stats}")
    
    async def _process_queue(self) -> None:
        """Process webhook queue"""
        while self.processing or self.queue:
            if not self.queue:
                await asyncio.sleep(0.1)
                continue
            
            event_type, data = self.queue.popleft()
            
            if event_type == "segment":
                tasks = [
                    client.send_segment(data)
                    for client in self.clients
                ]
                await asyncio.gather(*tasks, return_exceptions=True)
```

## Platform-Specific Integrations

### n8n Integration
```python
# src/vangohear/webhooks/n8n.py
from typing import Dict, Any
from .client import WebhookClient

class N8NWebhook(WebhookClient):
    """n8n-specific webhook implementation"""
    
    def __init__(self, webhook_url: str, workflow_id: Optional[str] = None):
        super().__init__(webhook_url)
        
        # Add n8n-specific headers
        if workflow_id:
            self.headers["X-N8N-Workflow-Id"] = workflow_id
    
    def format_segment_for_n8n(self, segment: Dict[str, Any]) -> Dict[str, Any]:
        """Format segment for n8n's expected structure"""
        return {
            "json": {
                "timestamp": segment.get("timestamp"),
                "text": segment.get("text"),
                "language": segment.get("language"),
                "confidence": segment.get("confidence"),
                "speaker": segment.get("speaker"),
                "session_id": segment.get("session_id")
            },
            "binary": {}
        }
    
    async def send_segment(self, segment: Dict[str, Any]) -> bool:
        """Send segment with n8n formatting"""
        formatted = self.format_segment_for_n8n(segment)
        return await self.send_event(
            WebhookEvent.SEGMENT_NEW,
            segment.get("session_id", "unknown"),
            formatted
        )
```

### Make (Integromat) Integration
```python
# src/vangohear/webhooks/make.py
from typing import Dict, Any
from .client import WebhookClient

class MakeWebhook(WebhookClient):
    """Make (Integromat) webhook implementation"""
    
    def __init__(self, webhook_url: str, scenario_id: Optional[str] = None):
        super().__init__(webhook_url)
        
        # Make expects flat JSON structure
        self.flatten_payload = True
    
    def format_segment_for_make(self, segment: Dict[str, Any]) -> Dict[str, Any]:
        """Format segment for Make's expected flat structure"""
        # Make prefers flat JSON without nested objects
        return {
            "event_type": "new_segment",
            "session_id": segment.get("session_id"),
            "segment_idx": segment.get("idx"),
            "segment_text": segment.get("text"),
            "segment_language": segment.get("language"),
            "segment_speaker": segment.get("speaker"),
            "segment_confidence": segment.get("confidence"),
            "segment_start": segment.get("start"),
            "segment_end": segment.get("end"),
            "timestamp": segment.get("timestamp")
        }
    
    async def send_segment(self, segment: Dict[str, Any]) -> bool:
        """Send segment with Make formatting"""
        formatted = self.format_segment_for_make(segment)
        return await self.send_event(
            WebhookEvent.SEGMENT_NEW,
            segment.get("session_id", "unknown"),
            formatted
        )
```

## Integration Examples

### n8n Workflow Example
```json
{
  "name": "VangoHear Transcript Processing",
  "nodes": [
    {
      "name": "Webhook",
      "type": "n8n-nodes-base.webhook",
      "position": [250, 300],
      "webhookId": "abc123",
      "parameters": {
        "httpMethod": "POST",
        "path": "vangohear-transcript",
        "responseMode": "onReceived",
        "responseData": "success"
      }
    },
    {
      "name": "Filter Spanish",
      "type": "n8n-nodes-base.filter",
      "position": [450, 300],
      "parameters": {
        "conditions": {
          "string": [
            {
              "value1": "={{$json[\"language\"]}}",
              "value2": "es"
            }
          ]
        }
      }
    },
    {
      "name": "Save to Database",
      "type": "n8n-nodes-base.postgres",
      "position": [650, 300],
      "parameters": {
        "operation": "insert",
        "table": "transcripts",
        "columns": "session_id,text,language,timestamp"
      }
    }
  ]
}
```

### Make Scenario Example
```javascript
// Make Custom Webhook Module
{
  "name": "VangoHear Receiver",
  "module": "webhook",
  "action": "listen",
  "parameters": {
    "name": "vangohear-segments",
    "data_structure": {
      "session_id": "text",
      "segment_text": "text",
      "segment_language": "text",
      "segment_confidence": "number",
      "timestamp": "date"
    }
  },
  "mapper": {
    // Route to Google Sheets
    "next": [{
      "module": "google-sheets",
      "action": "addRow",
      "values": {
        "Session": "{{session_id}}",
        "Text": "{{segment_text}}",
        "Language": "{{segment_language}}",
        "Confidence": "{{segment_confidence}}",
        "Time": "{{timestamp}}"
      }
    }]
  }
}
```

## Testing Webhooks

```python
# tests/test_webhooks.py
import pytest
import asyncio
from unittest.mock import AsyncMock, patch
from vangohear.webhooks.client import WebhookClient, WebhookEvent

@pytest.mark.asyncio
async def test_webhook_send():
    """Test webhook sending with mock server"""
    client = WebhookClient("https://example.com/webhook")
    
    with patch('httpx.AsyncClient.post') as mock_post:
        mock_post.return_value = AsyncMock(status_code=200)
        
        result = await client.send_event(
            WebhookEvent.SEGMENT_NEW,
            "test-session",
            {"text": "Hello world"}
        )
        
        assert result is True
        assert client.stats["sent"] == 1

@pytest.mark.asyncio
async def test_webhook_retry():
    """Test webhook retry logic"""
    client = WebhookClient(
        "https://example.com/webhook",
        retry_count=3,
        timeout=1.0
    )
    
    with patch('httpx.AsyncClient.post') as mock_post:
        # Fail twice, then succeed
        mock_post.side_effect = [
            AsyncMock(status_code=500),
            AsyncMock(status_code=500),
            AsyncMock(status_code=200)
        ]
        
        result = await client.send_event(
            WebhookEvent.SEGMENT_NEW,
            "test-session",
            {"text": "Retry test"}
        )
        
        assert result is True
        assert client.stats["retries"] == 2
```

### Manual Webhook Testing Script
```python
#!/usr/bin/env python3
# scripts/test_webhook.py
import asyncio
import click
from vangohear.webhooks.client import WebhookClient

@click.command()
@click.option('--url', required=True, help='Webhook URL to test')
@click.option('--count', default=5, help='Number of test segments')
async def test_webhook(url, count):
    """Test webhook endpoint with sample data"""
    client = WebhookClient(url)
    
    # Send session start
    await client.send_session_start({
        "id": "test-session-123",
        "title": "Webhook Test Session",
        "started_at": "2025-09-09T10:00:00Z"
    })
    
    # Send test segments
    for i in range(count):
        await client.send_segment({
            "idx": i + 1,
            "text": f"Test segment number {i + 1}",
            "language": "en" if i % 2 == 0 else "es",
            "confidence": 0.95,
            "session_id": "test-session-123"
        })
        await asyncio.sleep(1)
    
    # Send session end
    await client.send_session_end(
        "test-session-123",
        {"total_segments": count, "duration": "00:05:00"}
    )
    
    print(f"✅ Sent {count} test segments to {url}")
    print(f"📊 Stats: {client.get_stats()}")

if __name__ == "__main__":
    asyncio.run(test_webhook())
```

## Configuration

```yaml
# Webhook configuration in config.yaml
webhook:
  enabled: true
  endpoints:
    - url: "https://hooks.n8n.io/webhook/abc123"
      headers:
        Authorization: "Bearer token123"
      retry_count: 3
      timeout: 5.0
    
    - url: "https://hook.integromat.com/xyz789"
      platform: "make"
      retry_count: 2
      timeout: 10.0
  
  queue:
    max_size: 1000
    batch_size: 10
    flush_interval: 5.0
  
  filtering:
    min_confidence: 0.7
    languages: ["es", "en"]
    skip_silence: true
```

## Next Steps
1. Implement webhook client and manager
2. Add platform-specific formatters
3. Create webhook testing tools
4. Document webhook setup for n8n/Make
5. Move to `07-testing-strategy.md`

---
**Status**: 🔵 Ready for Implementation
**Dependencies**: httpx, asyncio
**Estimated Time**: 1-2 days