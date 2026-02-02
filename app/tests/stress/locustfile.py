"""
Locust Stress Test - Product Search
Stress test cho hệ thống tìm kiếm sản phẩm E-Commerce AI Agent

Cách chạy:
1. Interactive Web UI:
   locust -f tests/stress/locustfile.py --host=http://localhost:8000
   
2. Headless mode:
   locust -f tests/stress/locustfile.py --headless -u 10 -r 2 -t 5m --host=http://localhost:8000
"""

import uuid
import random
import time
from locust import HttpUser, task, between, events

# =============================================================================
# Product Search Queries
# =============================================================================

PRODUCT_QUERIES = [
    # Laptop
    "laptop gaming dưới 20 triệu",
    "laptop văn phòng nhẹ pin trâu",
    "laptop cho sinh viên IT",
    "Macbook Air M2 hay Dell XPS",
    
    # Phone
    "điện thoại Samsung pin trâu",
    "iPhone 15 Pro Max giá bao nhiêu",
    "điện thoại chụp ảnh đẹp dưới 10 triệu",
    "so sánh iPhone 15 và Samsung S24",
    
    # Audio
    "tai nghe bluetooth chống ồn",
    "loa bluetooth bass mạnh",
    "tai nghe gaming giá rẻ",
    
    # Tablets & Wearables
    "máy tính bảng cho học sinh",
    "smartwatch theo dõi sức khỏe",
    "iPad Pro hay Samsung Tab S9",
    
    # Accessories
    "bàn phím cơ cho gaming",
    "chuột không dây văn phòng",
    "ổ cứng SSD 1TB tốc độ cao",
]


# =============================================================================
# Locust User Class
# =============================================================================

class ProductSearchUser(HttpUser):
    """
    Simulates a user searching for products through the chat interface.
    Each user will:
    1. Login to get authentication token
    2. Send product search queries via /api/chat endpoint
    """
    
    wait_time = between(2, 5)  # Wait 2-5 seconds between requests
    token = None
    user_id = None
    
    def on_start(self):
        """
        Called when a simulated user starts.
        Performs login to get authentication token.
        """
        # Try to login with test credentials
        response = self.client.post(
            "/api/auth/login",
            json={
                "email": "test@example.com",
                "password": "testpassword123"
            }
        )
        
        if response.ok:
            data = response.json()
            self.token = data.get("access_token")
            self.user_id = data.get("user_id")
        else:
            # If login fails, try to register first
            register_resp = self.client.post(
                "/api/auth/register",
                json={
                    "email": "test@example.com",
                    "password": "testpassword123",
                    "full_name": "Test User"
                }
            )
            
            if register_resp.ok:
                # Login again after registration
                login_resp = self.client.post(
                    "/api/auth/login",
                    json={
                        "email": "test@example.com",
                        "password": "testpassword123"
                    }
                )
                if login_resp.ok:
                    data = login_resp.json()
                    self.token = data.get("access_token")
                    self.user_id = data.get("user_id")
    
    def get_headers(self):
        """Get request headers with authentication token."""
        if self.token:
            return {"Authorization": f"Bearer {self.token}"}
        return {}
    
    @task(10)
    def search_product(self):
        """
        Main task: Send a product search query.
        Higher weight (10) means this task runs more frequently.
        """
        if not self.token:
            return
        
        query = random.choice(PRODUCT_QUERIES)
        chat_id = str(uuid.uuid4())
        
        # Send chat request for product search
        with self.client.post(
            "/api/chat",
            headers=self.get_headers(),
            json={
                "id": chat_id,
                "messages": [
                    {
                        "role": "user",
                        "content": query
                    }
                ]
            },
            catch_response=True,
            name="/api/chat (product search)"
        ) as response:
            if response.ok:
                response.success()
            else:
                response.failure(f"Status {response.status_code}: {response.text[:100]}")
    
    @task(2)
    def health_check(self):
        """
        Lightweight health check task.
        Used to maintain baseline request rate.
        """
        self.client.get("/health", name="/health")
    
    @task(1)
    def get_chat_history(self):
        """
        Fetch user's chat history.
        Lower weight (1) means less frequent.
        """
        if not self.token:
            return
        
        self.client.get(
            "/api/history",
            headers=self.get_headers(),
            name="/api/history"
        )


# =============================================================================
# Custom Event Handlers for Metrics Collection
# =============================================================================

@events.request.add_listener
def on_request(request_type, name, response_time, response_length, exception, **kwargs):
    """
    Listen to all requests for custom metrics collection.
    This can be extended to log to files or external systems.
    """
    pass  # Placeholder for custom logging if needed


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    """Called when test starts."""
    print("=" * 60)
    print("🚀 Starting Product Search Stress Test")
    print("=" * 60)


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Called when test stops."""
    print("=" * 60)
    print("✅ Stress Test Completed")
    print("=" * 60)
