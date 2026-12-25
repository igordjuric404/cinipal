"""Entry point: apply migrations, then serve on port 3100."""

import logging

import uvicorn

from app.store import DEFAULT_ORG_ID, PostgresStore, database_url_from_env, migrate

from .app import create_app
from .settings import Settings
from .store import PostgresAuthStore


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()
    if settings.sign_in_problem:
        logging.getLogger("cinipal.control").warning("sign-in is off: %s", settings.sign_in_problem)
    database_url = database_url_from_env()
    migrate.apply_migrations(database_url)
    app = create_app(settings, PostgresAuthStore(PostgresStore(database_url)), DEFAULT_ORG_ID)
    # The access log would hold the OIDC code and state from the callback URL.
    uvicorn.run(app, host="0.0.0.0", port=3100, access_log=False)


if __name__ == "__main__":
    main()
