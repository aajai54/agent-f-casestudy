"""Pydantic schemas."""

from typing import Literal

from pydantic import BaseModel


class StatusResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    application: str
