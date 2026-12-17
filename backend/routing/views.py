"""HTTP endpoints. Thin layer: parse input, call the pure logic and providers,
shape the response. No business rules live here."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})
