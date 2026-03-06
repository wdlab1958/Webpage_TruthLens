"""
TruthLens Load Testing with Locust

Usage:
    locust -f tests/load/locustfile.py --host http://localhost:7000
    locust -f tests/load/locustfile.py --host http://localhost:7000 --headless -u 50 -r 5 -t 5m
"""
import json
import os
import time
from locust import HttpUser, task, between, events


class TruthLensUser(HttpUser):
    """Simulates a typical TruthLens platform user."""

    wait_time = between(1, 5)
    token = None
    user_email = None

    def on_start(self):
        """Register and login at start."""
        self.user_email = f"load_test_{id(self)}_{time.time_ns()}@test.com"
        res = self.client.post("/auth/register", json={
            "email": self.user_email,
            "password": "loadtest123",
            "name": "Load Test User",
        })
        if res.status_code in (200, 201):
            data = res.json()
            self.token = data.get("access_token")

    @property
    def auth_headers(self):
        if self.token:
            return {"Authorization": f"Bearer {self.token}"}
        return {}

    @task(5)
    def health_check(self):
        """High-frequency health check."""
        self.client.get("/health")

    @task(3)
    def get_history(self):
        """Get analysis history."""
        self.client.get(
            "/ai/detect/history",
            params={"page": 1, "limit": 20},
            headers=self.auth_headers,
        )

    @task(2)
    def get_analytics(self):
        """Get analytics data."""
        self.client.get("/ai/detect/analytics", headers=self.auth_headers)

    @task(2)
    def get_usage_stats(self):
        """Get usage statistics."""
        self.client.get("/ai/usage/stats", headers=self.auth_headers)

    @task(1)
    def get_profile(self):
        """Get user profile."""
        self.client.get("/users/me", headers=self.auth_headers)

    @task(1)
    def get_organizations(self):
        """Get organizations."""
        self.client.get("/organizations", headers=self.auth_headers)

    @task(1)
    def get_quota(self):
        """Check quota."""
        self.client.get("/organizations/me/quota", headers=self.auth_headers)

    @task(1)
    def get_metrics(self):
        """Prometheus metrics endpoint."""
        self.client.get("/metrics")


class AnalystUser(HttpUser):
    """Simulates an analyst performing detection tasks."""

    wait_time = between(3, 10)
    token = None

    def on_start(self):
        self.user_email = f"analyst_{id(self)}_{time.time_ns()}@test.com"
        res = self.client.post("/auth/register", json={
            "email": self.user_email,
            "password": "analystpass1",
            "name": "Analyst User",
        })
        if res.status_code in (200, 201):
            self.token = res.json().get("access_token")

    @property
    def auth_headers(self):
        if self.token:
            return {"Authorization": f"Bearer {self.token}"}
        return {}

    @task(3)
    def browse_history(self):
        """Browse analysis history with pagination."""
        import random
        page = random.randint(1, 5)
        self.client.get(
            "/ai/detect/history",
            params={"page": page, "limit": 20},
            headers=self.auth_headers,
        )

    @task(2)
    def search_history(self):
        """Search analysis history."""
        self.client.get(
            "/ai/detect/history",
            params={"page": 1, "limit": 20, "search": "video"},
            headers=self.auth_headers,
        )

    @task(1)
    def view_analytics(self):
        """View BI analytics."""
        self.client.get("/ai/detect/analytics", headers=self.auth_headers)
        self.client.get("/ai/usage/stats", headers=self.auth_headers)


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    print("TruthLens Load Test Starting...")
    print(f"Target: {environment.host}")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    print("TruthLens Load Test Complete.")
    stats = environment.runner.stats
    print(f"Total requests: {stats.total.num_requests}")
    print(f"Failures: {stats.total.num_failures}")
    print(f"Avg response time: {stats.total.avg_response_time:.0f}ms")
    print(f"RPS: {stats.total.current_rps:.1f}")
