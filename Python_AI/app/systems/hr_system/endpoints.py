from __future__ import annotations


class HRSystemEndpoints:
    """Centralized endpoint paths for the HRSystem API."""

    BASE = "/api/hr_system"
    ITEMS = f"{BASE}/items"
    ITEM_BY_ID = f"{BASE}/items/{{item_id}}"
    ALL = f"{BASE}/api/hr/all"
