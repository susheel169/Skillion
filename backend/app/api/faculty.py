from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import require_staff

router = APIRouter(prefix="/faculty/analytics", tags=["faculty access"])


class AnalyticsAccess(BaseModel):
    allowed: Literal[True] = True


@router.get("/access", dependencies=[Depends(require_staff)])
def check_analytics_access() -> AnalyticsAccess:
    return AnalyticsAccess()
