"""Entry point: apply migrations, then serve on port 3100."""

import logging
import os

import uvicorn

from app.store import DEFAULT_ORG_ID, PostgresStore, database_url_from_env, migrate
from common.crypto import EnvelopeCrypto, kek_provider_from_env
from connectors.service import ConnectionService
from connectors.store import PostgresConnectionStore
from gateway.http import EgressConfig
from secrets_store import SecretStore, redact_text
from secrets_store.store import secret_repo_for_store
from tools.registry import registry_for_store
from tools.server import ToolServer

from .app import create_app
from .ingest.alerts import RedactingAccessLogFormatter
from .ingest.store import PostgresAlertStore
from .settings import Settings
from .store import PostgresAuthStore


def _configure_access_logger() -> None:
    access_logger = logging.getLogger("cinipal.control.access")
    if not access_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(RedactingAccessLogFormatter("%(levelname)s:%(name)s:%(message)s"))
        access_logger.addHandler(handler)
        access_logger.propagate = False


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    _configure_access_logger()
    settings = Settings.from_env()
    if settings.sign_in_problem:
        logging.getLogger("cinipal.control").warning("sign-in is off: %s", settings.sign_in_problem)
    database_url = database_url_from_env()
    migrate.check_startup_schema(database_url)
    pg_store = PostgresStore(database_url, pool_size=8)
    try:
        crypto = EnvelopeCrypto(kek_provider_from_env(create_if_missing=False), pg_store)
        if os.environ.get("CINIPAL_RUNTIME_DATABASE_URL", "").strip():
            crypto.verify_ready(DEFAULT_ORG_ID)
        secret_store = SecretStore(crypto, pg_store)
        pg_store.crypto = crypto
    except Exception as exc:
        if os.environ.get("CINIPAL_RUNTIME_DATABASE_URL", "").strip():
            raise RuntimeError("The production control service requires a readable KEK or configured KMS.") from exc
        # A missing bind-mounted KEK must not take the web app down (control/compose.yml);
        # the credential APIs then answer 503 until the key file or KMS is configured.
        logging.getLogger("cinipal.control").warning("credential store is off: %s", redact_text(str(exc)))
        secret_store = None
    connection_store = PostgresConnectionStore(database_url)
    from tools.mcp_servers import PostgresMcpServerStore
    connection_service = ConnectionService(
        connection_store, secret_store, secret_repo=secret_repo_for_store(pg_store), audit_store=pg_store,
        mcp_servers=PostgresMcpServerStore(database_url),
    )
    domains = tuple(part.strip() for part in os.environ.get(
        "TOOLS_EGRESS_ALLOW_LIST", "lgtm,orders-sync,localhost,127.0.0.1",
    ).split(",") if part.strip())
    tool_server = ToolServer(
        tool_registry=registry_for_store(pg_store), evidence_store=pg_store,
        secret_store=secret_store, connection_store=connection_store,
        egress_config=EgressConfig(domain_allow_list=domains, allow_all_domains=os.environ.get(
            "TOOLS_EGRESS_ALLOW_ALL", "",
        ).lower() in {"1", "true", "yes"}),
    )
    app = create_app(settings, PostgresAuthStore(pg_store), DEFAULT_ORG_ID,
                     secret_store=secret_store, connection_store=connection_store,
                     connection_service=connection_service,
                     connection_test_query=tool_server.test_query,
                     connection_job_operation=tool_server.job_operation,
                     alert_store=PostgresAlertStore(pg_store))
    # The access log would hold the OIDC code and state from the callback URL.
    try:
        uvicorn.run(app, host="0.0.0.0", port=3100, access_log=False)
    finally:
        pg_store.close()


if __name__ == "__main__":
    main()
