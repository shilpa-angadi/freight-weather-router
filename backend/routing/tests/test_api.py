"""Endpoint smoke tests that run under Django's test runner."""

from __future__ import annotations

import tempfile
from pathlib import Path

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase


class HealthEndpoint(APITestCase):
    def test_health_returns_ok(self) -> None:
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {"status": "ok"})


class ApiCatchAll(APITestCase):
    """Unknown /api/ paths must 404, not fall through to the SPA catch-all and
    return the index page. A stale plan link should error honestly.

    FRONTEND_DIST is pointed at a temp dir holding an index.html, so when the
    SPA handler is (wrongly) reached it returns a 200 the assertions can catch,
    independent of whether a real frontend build is present.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        (Path(self._tmp.name) / "index.html").write_text(
            "<!doctype html><title>SPA</title><div id=root></div>"
        )
        self._override = override_settings(FRONTEND_DIST=Path(self._tmp.name))
        self._override.enable()
        self.addCleanup(self._override.disable)
        self.addCleanup(self._tmp.cleanup)

    def test_unknown_api_path_returns_404(self) -> None:
        for path in ("/api/nonexistent/", "/api/plan/bogus-id/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
                self.assertNotIn(b"id=root", response.content)

    def test_root_still_serves_the_spa(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn(b"id=root", response.content)
