import json
import os
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Connection, make_url
from sqlalchemy.exc import SQLAlchemyError

Row = dict[str, Any]


def database_url() -> URL:
    url = make_url(os.environ["DATABASE_URL"])
    if url.password is None and "POSTGRES_PASSWORD" in os.environ:
        return url.set(password=os.environ["POSTGRES_PASSWORD"])
    return url

PROFILE_COLUMNS = """
    user_id, skills, hours AS hours_per_week, weeks_available, team AS team_size, compute, goal, interests, profile_version
"""
LATEST_VERDICT = """
    LEFT JOIN LATERAL (
        SELECT v.verdict, v.stability, v.score FROM verdicts v
        WHERE v.version_id = iv.id ORDER BY v.id DESC LIMIT 1
    ) AS latest ON true
"""


def one(conn: Connection, sql: str, **values: Any) -> Row | None:
    row = conn.execute(text(sql), values).mappings().first()
    return dict(row) if row is not None else None


class Postgres:
    def __init__(self, url: URL):
        self.engine = create_engine(
            url, pool_pre_ping=True, pool_size=5, max_overflow=2, pool_timeout=3,
            connect_args={"connect_timeout": 3, "options": f"{url.query.get('options', '')} -c statement_timeout=5000"},
            hide_parameters=True,
        )

    def ping(self) -> bool:
        try:
            with self.engine.connect() as conn:
                return conn.execute(text("SELECT 1")).scalar_one() == 1
        except SQLAlchemyError:
            return False

    def close(self) -> None:
        self.engine.dispose()

    def create_user(self, user_id: str, email: str, password_hash: str) -> Row | None:
        with self.engine.begin() as conn:
            return one(conn, """
                INSERT INTO users (id, email, hash) VALUES (:user_id, :email, :password_hash)
                ON CONFLICT (email) DO NOTHING RETURNING id AS user_id, email
            """, user_id=user_id, email=email, password_hash=password_hash)

    def user_by_email(self, email: str) -> Row | None:
        with self.engine.connect() as conn:
            return one(conn, "SELECT id AS user_id, email, hash AS password_hash FROM users WHERE email=:email", email=email)

    def user_by_id(self, user_id: str) -> Row | None:
        with self.engine.connect() as conn:
            return one(conn, "SELECT id AS user_id, email FROM users WHERE id=:user_id", user_id=user_id)

    def profile(self, user_id: str) -> Row | None:
        with self.engine.connect() as conn:
            return one(conn, f"SELECT {PROFILE_COLUMNS} FROM profiles WHERE user_id=:user_id", user_id=user_id)

    def put_profile(self, profile: Row) -> tuple[Row | None, bool]:
        with self.engine.begin() as conn:
            updated = one(conn, f"""
                INSERT INTO profiles (user_id, skills, hours, weeks_available, team, compute, goal, interests)
                SELECT id, :skills, :hours_per_week, :weeks_available, :team_size, :compute, :goal, :interests
                FROM users WHERE id=:user_id
                ON CONFLICT (user_id) DO UPDATE SET
                    skills=EXCLUDED.skills, hours=EXCLUDED.hours, weeks_available=EXCLUDED.weeks_available,
                    team=EXCLUDED.team, compute=EXCLUDED.compute, goal=EXCLUDED.goal, interests=EXCLUDED.interests,
                    profile_version=profiles.profile_version+1, updated_at=now()
                WHERE (profiles.skills, profiles.hours, profiles.weeks_available, profiles.team, profiles.compute,
                       profiles.goal, profiles.interests)
                    IS DISTINCT FROM
                      (EXCLUDED.skills, EXCLUDED.hours, EXCLUDED.weeks_available, EXCLUDED.team, EXCLUDED.compute,
                       EXCLUDED.goal, EXCLUDED.interests)
                RETURNING {PROFILE_COLUMNS}
            """, **profile)
            if updated is not None:
                return updated, True
            current = one(conn, f"SELECT {PROFILE_COLUMNS} FROM profiles WHERE user_id=:user_id", user_id=profile["user_id"])
            return current, False

    def create_idea(self, idea_id: str, idea: Row) -> Row | None:
        with self.engine.begin() as conn:
            row = one(conn, """
                INSERT INTO ideas (id, user_id, title, source)
                SELECT :idea_id, id, :title, :source FROM users WHERE id=:user_id
                RETURNING id AS idea_id, title, source
            """, idea_id=idea_id, **idea)
            if row is None:
                return None
            conn.execute(text("INSERT INTO idea_versions (idea_id, version, text) VALUES (:idea_id, 1, :text)"),
                         {"idea_id": idea_id, "text": idea["text"]})
            return {**row, "version": 1}

    def ideas(self, user_id: str, after: str, limit: int) -> list[Row]:
        with self.engine.connect() as conn:
            rows = conn.execute(text(f"""
                SELECT i.id AS idea_id, i.title, iv.version AS latest_version, latest.verdict, latest.stability, latest.score
                FROM ideas i
                JOIN LATERAL (
                    SELECT id, version FROM idea_versions WHERE idea_id=i.id ORDER BY version DESC LIMIT 1
                ) AS iv ON true
                {LATEST_VERDICT}
                WHERE i.user_id=:user_id AND i.id>:after ORDER BY i.id LIMIT :limit
            """), {"user_id": user_id, "after": after, "limit": limit}).mappings()
            return [dict(row) for row in rows]

    def add_version(self, user_id: str, idea_id: str, idea_text: str, *, reuse_unchanged: bool = False) -> Row | None:
        with self.engine.begin() as conn:
            parent = one(conn, "SELECT id FROM ideas WHERE id=:idea_id AND user_id=:user_id FOR UPDATE", idea_id=idea_id, user_id=user_id)
            if parent is None:
                return None
            if reuse_unchanged:
                latest = one(conn, """
                    SELECT idea_id, version, text, created_at FROM idea_versions
                    WHERE idea_id=:idea_id ORDER BY version DESC LIMIT 1
                """, idea_id=idea_id)
                if latest is not None and latest["text"] == idea_text:
                    return latest
            return one(conn, """
                INSERT INTO idea_versions (idea_id, version, text)
                SELECT :idea_id, COALESCE(MAX(version), 0)+1, :text FROM idea_versions WHERE idea_id=:idea_id
                RETURNING idea_id, version, text, created_at
            """, idea_id=idea_id, text=idea_text)

    def versions(self, user_id: str, idea_id: str) -> list[Row] | None:
        with self.engine.connect() as conn:
            if one(conn, "SELECT id FROM ideas WHERE user_id=:user_id AND id=:idea_id", user_id=user_id, idea_id=idea_id) is None:
                return None
            rows = conn.execute(text(f"""
                SELECT iv.idea_id, iv.version, iv.text, iv.created_at, latest.verdict, latest.stability, latest.score
                FROM idea_versions iv {LATEST_VERDICT} WHERE iv.idea_id=:idea_id ORDER BY iv.version DESC
            """), {"idea_id": idea_id}).mappings()
            return [dict(row) for row in rows]

    def save_verdict(self, user_id: str, card: Row) -> Row | None:
        with self.engine.begin() as conn:
            version = one(conn, """
                SELECT iv.id FROM idea_versions iv JOIN ideas i ON i.id=iv.idea_id
                WHERE i.user_id=:user_id AND iv.idea_id=:idea_id AND iv.version=:version FOR UPDATE OF iv
            """, user_id=user_id, idea_id=card["idea_id"], version=card["version"])
            if version is None:
                return None
            existing = one(conn, """
                SELECT card FROM verdicts WHERE version_id=:version_id AND run_id=:run_id ORDER BY id DESC LIMIT 1
            """, version_id=version["id"], run_id=card["run_id"])
            if existing is not None:
                return existing["card"]
            verdict_id = conn.execute(text("""
                INSERT INTO verdicts (version_id, verdict, stability, score, confidence, run_id, versions, card)
                VALUES (:version_id, :verdict, :stability, :score, :confidence, :run_id, CAST(:versions AS jsonb), CAST(:card AS jsonb))
                RETURNING id
            """), {
                "version_id": version["id"], "verdict": card["verdict"], "stability": card["stability"], "score": card["score"],
                "confidence": card["confidence"], "run_id": card["run_id"], "versions": json.dumps(card["versions"]),
                "card": json.dumps(card),
            }).scalar_one()
            conn.execute(text("""
                INSERT INTO dimension_scores (verdict_id, dimension, score, conf, evidence, rubric_version, model)
                VALUES (:verdict_id, :dimension, :score, :confidence, :evidence_ids, :rubric_version, :model)
            """), [{**score, "verdict_id": verdict_id} for score in card["scores"]])
            return card

    def verdict(self, user_id: str, idea_id: str, version: int | None) -> Row | None:
        with self.engine.connect() as conn:
            row = one(conn, """
                SELECT v.card FROM verdicts v JOIN idea_versions iv ON iv.id=v.version_id JOIN ideas i ON i.id=iv.idea_id
                WHERE i.user_id=:user_id AND i.id=:idea_id AND (:version IS NULL OR iv.version=:version)
                ORDER BY iv.version DESC, v.id DESC LIMIT 1
            """, user_id=user_id, idea_id=idea_id, version=version)
            return row["card"] if row is not None else None

    def put_approval(self, values: Row) -> Row:
        with self.engine.begin() as conn:
            row = one(conn, """
                INSERT INTO approvals (run_id, action, decision, cost_usd, decided_at)
                VALUES (:run_id, :action, :decision, :cost_usd, CASE WHEN :decision <> 'pending' THEN now() END)
                ON CONFLICT (run_id, action) DO UPDATE SET decision=EXCLUDED.decision,
                    cost_usd=COALESCE(EXCLUDED.cost_usd, approvals.cost_usd), decided_at=EXCLUDED.decided_at
                WHERE approvals.decision='pending' RETURNING *
            """, **values)
            if row is None:
                row = one(conn, "SELECT * FROM approvals WHERE run_id=:run_id AND action=:action",
                          run_id=values["run_id"], action=values["action"])
            assert row is not None
            return row

    def approvals(self, run_id: str) -> list[Row]:
        with self.engine.connect() as conn:
            rows = conn.execute(text("SELECT * FROM approvals WHERE run_id=:run_id ORDER BY action"), {"run_id": run_id}).mappings()
            return [dict(row) for row in rows]
