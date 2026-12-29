from __future__ import annotations

from app.systems.base.exceptions import SystemDomainError


class HRSystemSystemError(SystemDomainError):
    """Raised on HRSystem system integration failures."""

    system_name = "hr_system"
