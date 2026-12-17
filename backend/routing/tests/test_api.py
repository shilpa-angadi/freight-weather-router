"""Endpoint smoke tests that run under Django's test runner."""

from __future__ import annotations

from rest_framework import status
from rest_framework.test import APITestCase


class HealthEndpoint(APITestCase):
    def test_health_returns_ok(self) -> None:
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {"status": "ok"})
