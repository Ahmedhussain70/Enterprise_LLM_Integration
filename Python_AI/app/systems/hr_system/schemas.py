from __future__ import annotations

from app.systems.base.schemas import DotNetModel


class HRSystemItemResponse(DotNetModel):
    id: int
    name: str


class GetResponse(DotNetModel):
    pass


class HRResponse(DotNetModel):
    pass


class AllResponse(DotNetModel):
    pass
