import os

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from .repositories.postgres import Postgres, database_url


def main() -> None:
    url = database_url()
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    postgres = Postgres(url)
    try:
        with postgres.engine.begin() as conn:
            # A deployment can briefly start two migration containers against the same database.
            conn.execute(text("SELECT pg_advisory_xact_lock(8008)"))
            command.upgrade(Config("alembic.ini"), "heads")
    finally:
        postgres.close()


if __name__ == "__main__":
    main()
