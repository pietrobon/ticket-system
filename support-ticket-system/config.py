"""Configuration management for the Support Ticket System.

Database settings come entirely from the environment variables that Databricks
Apps injects when a Lakebase (``postgres``) resource is attached to the app:
``PGHOST``, ``PGPORT``, ``PGDATABASE``, ``PGUSER``, ``PGSSLMODE`` and
``LAKEBASE_ENDPOINT``.

No credential is stored here or anywhere else in the repo. The connection
password is a short-lived OAuth token minted at connection time from the app's
own service principal identity — see ``database.py``.
"""

import logging
import os
from dataclasses import dataclass
from typing import List, Optional

logger = logging.getLogger(__name__)


class ConfigError(RuntimeError):
    """Raised when required configuration is missing from the environment."""


def _resolve_host(endpoint: str) -> Optional[str]:
    """Look the endpoint hostname up via the SDK.

    Only used as a fallback when ``PGHOST`` is not in the environment.

    Args:
        endpoint: Lakebase endpoint resource path

    Returns:
        Hostname, or None if it could not be resolved
    """
    try:
        from databricks.sdk import WorkspaceClient

        status = WorkspaceClient().postgres.get_endpoint(name=endpoint).status
        return status.hosts.host
    except Exception:
        logger.warning("Could not resolve host for endpoint %s", endpoint, exc_info=True)
        return None


def _resolve_endpoint(host: str) -> Optional[str]:
    """Find the Lakebase endpoint resource path that serves a hostname.

    Databricks Apps injects ``PGHOST`` but does not always inject
    ``LAKEBASE_ENDPOINT``, and the endpoint path is what mints OAuth tokens.
    The endpoint's uid is the leading label of its hostname
    (``ep-round-glade-xxxx.database…``), so the branch's endpoints are listed
    and matched on host.

    Args:
        host: Postgres hostname from ``PGHOST``

    Returns:
        Endpoint resource path, or None if it could not be determined
    """
    branch = os.environ.get("LAKEBASE_BRANCH", "").strip()
    try:
        from databricks.sdk import WorkspaceClient

        client = WorkspaceClient()
        branches = (
            [branch]
            if branch
            else [
                b.name
                for project in client.postgres.list_projects()
                for b in client.postgres.list_branches(parent=project.name)
            ]
        )
        for branch_name in branches:
            for endpoint in client.postgres.list_endpoints(parent=branch_name):
                if endpoint.status and endpoint.status.hosts.host == host:
                    logger.info("Resolved Lakebase endpoint %s", endpoint.name)
                    return endpoint.name
    except Exception:
        logger.warning("Could not resolve the Lakebase endpoint", exc_info=True)
    return None


@dataclass(frozen=True)
class DatabaseConfig:
    """Lakebase Postgres connection settings."""

    host: str
    port: int
    database: str
    user: str
    endpoint: Optional[str] = None
    password: Optional[str] = None
    sslmode: str = "require"

    @classmethod
    def from_env(cls) -> "DatabaseConfig":
        """Build the connection settings from the environment.

        Returns:
            DatabaseConfig instance

        Raises:
            ConfigError: If any required variable is missing. The message names
                every missing variable so the cause is obvious in the app logs.
        """
        logger.info(
            "Lakebase-related environment variables present: %s",
            sorted(
                name
                for name in os.environ
                if name.startswith("PG") or name.startswith("LAKEBASE")
            ),
        )

        endpoint = os.environ.get("LAKEBASE_ENDPOINT", "").strip()
        host = os.environ.get("PGHOST", "").strip()
        database = os.environ.get("PGDATABASE", "").strip()
        user = os.environ.get("PGUSER", "").strip()
        password = os.environ.get("PGPASSWORD", "").strip()

        if not host and endpoint:
            host = _resolve_host(endpoint) or ""
        if not endpoint and host:
            endpoint = _resolve_endpoint(host) or ""

        missing: List[str] = [
            name
            for name, value in (
                ("PGHOST", host),
                ("PGDATABASE", database),
                ("PGUSER", user),
            )
            if not value
        ]
        if missing:
            raise ConfigError(
                "Missing Lakebase environment variables: "
                + ", ".join(missing)
                + ". Attach the Lakebase database to the app as a `postgres` "
                "resource (see databricks.yml) and redeploy."
            )
        if not endpoint and not password:
            raise ConfigError(
                "No Lakebase credential available: neither LAKEBASE_ENDPOINT "
                "(used to mint a short-lived OAuth token) nor PGPASSWORD is set."
            )

        return cls(
            host=host,
            port=int(os.environ.get("PGPORT", "5432")),
            database=database,
            user=user,
            endpoint=endpoint or None,
            password=password or None,
            sslmode=os.environ.get("PGSSLMODE", "require"),
        )


@dataclass
class AppConfig:
    """Application-wide configuration settings."""

    page_title: str = "Support Ticket System"
    page_icon: str = "🎫"
    layout: str = "centered"
    initial_sidebar_state: str = "expanded"

    # Ticket taxonomy
    ticket_statuses: tuple = ('open', 'in_progress', 'resolved')
    ticket_priorities: tuple = ('low', 'medium', 'high', 'urgent')
    ticket_categories: tuple = (
        'access', 'data', 'dashboard', 'performance', 'billing', 'other'
    )

    # UI settings
    tickets_per_page: int = 100
    max_message_length: int = 5000

    # How long cached reads stay fresh, in seconds
    cache_ttl: int = 30


app_config = AppConfig()
