"""Entry point: apply migrations, then serve on port 3100."""

import logging

import uvicorn

from app.store import DEFAULT_ORG_ID, PostgresStore, database_url_from_env, migrate
from common.crypto import key_provider_from_env
from connectors.service import ConnectionService
from connectors.store import PostgresConnectionStore
from secrets_store import PostgresSecretStore, redact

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
    try:
        secret_store = PostgresSecretStore(database_url, key_provider_from_env())
    except Exception as exc:
        # A missing bind-mounted KEK must not take the web app down (control/compose.yml);
        # the revocation API then answers 503 until the key file or KMS is configured.
        logging.getLogger("cinipal.control").warning("credential store is off: %s", redact(exc))
        secret_store = None
    connection_store = PostgresConnectionStore(database_url)
    connection_service = ConnectionService(connection_store, secret_store) if secret_store is not None else None
    app = create_app(settings, PostgresAuthStore(PostgresStore(database_url)), DEFAULT_ORG_ID,
                     secret_store=secret_store, connection_store=connection_store,
                     connection_service=connection_service)
    # The access log would hold the OIDC code and state from the callback URL.
    uvicorn.run(app, host="0.0.0.0", port=3100, access_log=False)


if __name__ == "__main__":
    main()
