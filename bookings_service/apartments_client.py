"""HTTP client for the apartments service: the booking service only needs to look
an apartment up when its replica doesn't know it yet, and to check that the
service is up for the app's health check."""
from __future__ import annotations

from common.client import ServiceClient


class HttpApartments(ServiceClient):
    name = "apartments"

    def get(self, apt_id: int) -> dict:
        return self.call("GET", f"/api/apartments/{apt_id}")

    def check_health(self) -> None:
        """Raise ServiceUnavailableError if the service doesn't answer."""
        self.call("GET", "/api/apartments/health")
