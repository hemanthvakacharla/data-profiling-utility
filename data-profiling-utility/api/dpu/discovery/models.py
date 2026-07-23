"""Discovery response models."""

from __future__ import annotations

from pydantic import BaseModel


class DatabaseInfo(BaseModel):
    name: str
    status: str | None = None
    read_only: bool = False
    accessible: bool = True


class ObjectInfo(BaseModel):
    schema_name: str
    name: str
    object_type: str  # TABLE | VIEW
    column_count: int
    estimated_rows: int | None = None


class SchemaInfo(BaseModel):
    name: str
    table_count: int
    view_count: int
