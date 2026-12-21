"""Agents and builders come straight from the shared "user".users table."""
from __future__ import annotations

from typing import List

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.core.geo import GeoPoint
from app.domain.enums import ProfessionalRole
from app.domain.models import Professional


class UserTableDirectory:
    def __init__(self, engine: Engine):
        self._engine = engine

    def list_professionals(self) -> List[Professional]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT u.id::text AS id, u.role, u.email, u.email_verified,
                           TRIM(BOTH ' ' FROM CONCAT(u.first_name, ' ', COALESCE(u.last_name, ''))) AS name,
                           l.city, l.latitude, l.longitude
                    FROM "user".users u
                    LEFT JOIN api_gateway.locations l ON l.id = u.location_id
                    WHERE u.role IN ('AGENT', 'BUILDER')
                      AND u.is_active
                      AND u.deleted_at IS NULL
                    """
                )
            ).mappings().all()
        result = []
        for row in rows:
            point = None
            if row["latitude"] is not None and row["longitude"] is not None:
                point = GeoPoint(float(row["latitude"]), float(row["longitude"]))
            result.append(
                Professional(
                    user_id=row["id"],
                    role=ProfessionalRole(row["role"]),
                    name=row["name"] or "",
                    email=row["email"] or "",
                    email_verified=bool(row["email_verified"]),
                    city=row["city"] or "",
                    location=point,
                )
            )
        return result

    def is_auto_generated(self, post_id: str) -> bool:
        with self._engine.connect() as conn:
            value = conn.execute(
                text('SELECT is_auto_generated FROM "post".posts WHERE id::text = :post_id'),
                {"post_id": post_id},
            ).scalar()
        return bool(value)
