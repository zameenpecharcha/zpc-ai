"""Agents and builders come straight from the shared "user".users table."""
from __future__ import annotations

import logging
from typing import List, Optional

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.geo import GeoPoint
from app.domain.enums import ProfessionalRole
from app.domain.models import PostSnapshot, Professional

logger = logging.getLogger("zpc.ai.directory")

_POST_SQL = """
    SELECT user_id::text AS user_id, title, content, post_type, visibility, status,
           is_anonymous, {auto_generated} AS is_auto_generated, deleted_at
    FROM "post".posts
    WHERE id::text = :post_id
"""


class UserTableDirectory:
    def __init__(self, engine: Engine):
        self._engine = engine
        self._has_auto_generated: Optional[bool] = None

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

    def post_record(self, post_id: str) -> Optional[PostSnapshot]:
        auto_expr = "COALESCE(is_auto_generated, FALSE)" if self._auto_generated_available() else "FALSE"
        try:
            with self._engine.connect() as conn:
                row = conn.execute(
                    text(_POST_SQL.format(auto_generated=auto_expr)),
                    {"post_id": post_id},
                ).mappings().first()
        except SQLAlchemyError:
            logger.exception("Failed to load post %s from the database", post_id)
            return None
        if not row:
            return None
        status = "DELETED" if row["deleted_at"] is not None else (row["status"] or "")
        return PostSnapshot(
            post_id=post_id,
            author_id=row["user_id"] or "",
            title=row["title"] or "",
            content=row["content"] or "",
            post_type=row["post_type"] or "DISCUSSION",
            visibility=row["visibility"] or "",
            status=status,
            is_anonymous=bool(row["is_anonymous"]),
            is_auto_generated=bool(row["is_auto_generated"]),
            author_role=self.author_role(row["user_id"] or ""),
        )

    def is_auto_generated(self, post_id: str) -> bool:
        record = self.post_record(post_id)
        return bool(record and record.is_auto_generated)

    def author_role(self, user_id: str) -> str:
        if not user_id:
            return ""
        try:
            with self._engine.connect() as conn:
                role = conn.execute(
                    text(
                        """
                        SELECT role
                        FROM "user".users
                        WHERE id::text = :user_id
                          AND deleted_at IS NULL
                        """
                    ),
                    {"user_id": user_id},
                ).scalar()
        except SQLAlchemyError:
            logger.exception("Failed to load role for user %s", user_id)
            return ""
        return str(role or "").strip().upper()

    def _auto_generated_available(self) -> bool:
        if self._has_auto_generated is not None:
            return self._has_auto_generated
        try:
            with self._engine.connect() as conn:
                found = conn.execute(
                    text(
                        """
                        SELECT 1
                        FROM information_schema.columns
                        WHERE table_schema = 'post'
                          AND table_name = 'posts'
                          AND column_name = 'is_auto_generated'
                        """
                    )
                ).scalar()
            self._has_auto_generated = bool(found)
        except SQLAlchemyError:
            logger.exception("Could not check post.posts.is_auto_generated")
            self._has_auto_generated = False
        return self._has_auto_generated
