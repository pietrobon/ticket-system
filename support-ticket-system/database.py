"""Database connection and operations for the Support Ticket System.

Connections go to Lakebase Postgres through a pooled connection manager. The
password is a short-lived OAuth token minted for the app's service principal,
so no credential is ever stored in code, in the repo, or in a secret scope.
"""

import logging
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import psycopg2
import streamlit as st
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool
from databricks.sdk import WorkspaceClient

from config import DatabaseConfig, app_config

logger = logging.getLogger(__name__)

# Lakebase OAuth tokens are valid for one hour. Recycle the pool well before
# that so no connection is opened with a token that is about to expire.
TOKEN_LIFETIME = timedelta(minutes=45)

POOL_MIN_CONN = 1
POOL_MAX_CONN = 8


class LakebasePool:
    """A Postgres connection pool that refreshes its OAuth token.

    The token is only used when a connection is *opened*, so refreshing means
    building a new pool. Connections handed out are checked with a lightweight
    ping first, which also covers the endpoint waking up from scale-to-zero.
    """

    def __init__(self, config: DatabaseConfig):
        """Initialize the pool manager.

        Args:
            config: Lakebase connection settings
        """
        self.config = config
        self._pool: Optional[ThreadedConnectionPool] = None
        self._pool_created_at: Optional[datetime] = None
        self._lock = threading.Lock()
        self._workspace = WorkspaceClient() if config.endpoint else None

    def _mint_token(self) -> str:
        """Get the password for a new connection.

        Prefers a freshly minted OAuth token for the app's own identity; falls
        back to a platform-injected ``PGPASSWORD`` when no endpoint path is
        available.

        Returns:
            The value to use as the Postgres password
        """
        if self._workspace is None:
            return self.config.password

        credential = self._workspace.postgres.generate_database_credential(
            endpoint=self.config.endpoint
        )
        return credential.token

    def _build_pool(self) -> ThreadedConnectionPool:
        """Create a new connection pool with a fresh token.

        Returns:
            A ready-to-use connection pool
        """
        return ThreadedConnectionPool(
            POOL_MIN_CONN,
            POOL_MAX_CONN,
            host=self.config.host,
            port=self.config.port,
            dbname=self.config.database,
            user=self.config.user,
            password=self._mint_token(),
            sslmode=self.config.sslmode,
            connect_timeout=10,
            application_name="support-ticket-system",
        )

    def _expired(self) -> bool:
        """Check whether the pool's token is due for renewal.

        Returns:
            True if the pool should be rebuilt
        """
        if self._pool is None or self._pool_created_at is None:
            return True
        return datetime.now(timezone.utc) - self._pool_created_at > TOKEN_LIFETIME

    def _get_pool(self) -> ThreadedConnectionPool:
        """Get the current pool, rebuilding it if the token has aged out.

        Returns:
            A connection pool with a valid token
        """
        with self._lock:
            if self._expired():
                self._close_locked()
                self._pool = self._build_pool()
                self._pool_created_at = datetime.now(timezone.utc)
                logger.info("Opened Lakebase connection pool to %s", self.config.host)
            return self._pool

    def _close_locked(self) -> None:
        """Close the current pool. Caller must hold the lock."""
        if self._pool is not None:
            try:
                self._pool.closeall()
            except Exception:
                logger.warning("Failed to close Lakebase pool", exc_info=True)
            self._pool = None
            self._pool_created_at = None

    def reset(self) -> None:
        """Discard the pool so the next call reconnects with a fresh token."""
        with self._lock:
            self._close_locked()

    @contextmanager
    def connection(self):
        """Borrow a connection from the pool.

        The transaction is committed on clean exit and rolled back on error,
        then the connection is returned to the pool.

        Yields:
            psycopg2.connection: A live connection
        """
        pool = self._get_pool()
        conn = pool.getconn()
        try:
            # Cheap liveness check: a pooled connection may have been closed by
            # the server while idle, or while the endpoint was suspended.
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
            conn.rollback()

            yield conn
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                logger.debug("Rollback failed on a broken connection", exc_info=True)
            raise
        finally:
            pool.putconn(conn, close=conn.closed != 0)


class DatabaseConnection:
    """Executes queries against Lakebase Postgres."""

    def __init__(self, config: Optional[DatabaseConfig] = None):
        """Initialize the query executor.

        Args:
            config: Connection settings. Read from the environment if omitted.
        """
        self.config = config or DatabaseConfig.from_env()
        self.pool = LakebasePool(self.config)

    def execute_query(
        self,
        query: str,
        params: tuple = None,
        fetch: str = 'all'
    ) -> Optional[List[Dict[str, Any]]]:
        """Execute a database query and return results.

        Writes are committed when the statement completes without error,
        including ``INSERT ... RETURNING`` (``fetch='one'``).

        Args:
            query: SQL query string
            params: Query parameters
            fetch: 'all', 'one', or 'none'

        Returns:
            Query results as list of dictionaries, a single dictionary, or None
        """
        try:
            return self._execute(query, params, fetch)
        except psycopg2.OperationalError:
            # Stale pool: expired token, recycled server-side connection, or an
            # endpoint that had scaled to zero. Reconnect once and retry.
            logger.warning("Lakebase connection failed; reconnecting", exc_info=True)
            self.pool.reset()
            return self._execute(query, params, fetch)

    def _execute(
        self,
        query: str,
        params: tuple = None,
        fetch: str = 'all'
    ) -> Optional[List[Dict[str, Any]]]:
        """Run a single attempt of a query.

        Args:
            query: SQL query string
            params: Query parameters
            fetch: 'all', 'one', or 'none'

        Returns:
            Query results, or None when nothing is fetched
        """
        with self.pool.connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(query, params or ())

                if fetch == 'all':
                    return [dict(row) for row in cur.fetchall()]
                if fetch == 'one':
                    row = cur.fetchone()
                    return dict(row) if row else None
                return None


class TicketRepository:
    """Repository for ticket-related database operations."""

    def __init__(self, db: DatabaseConnection):
        """Initialize the ticket repository.

        Args:
            db: Database connection instance
        """
        self.db = db

    def get_all_tickets(self) -> List[Dict[str, Any]]:
        """Fetch all tickets ordered by creation date.

        Returns:
            List of ticket dictionaries
        """
        query = """
            SELECT ticket_id, title, status, priority, category,
                   created_by, created_at, updated_at
            FROM tickets
            ORDER BY created_at DESC
            LIMIT %s
        """
        return self.db.execute_query(query, (app_config.tickets_per_page,), fetch='all')

    def get_ticket_by_id(self, ticket_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a single ticket by ID.

        Args:
            ticket_id: ID of the ticket to fetch

        Returns:
            Ticket dictionary or None if not found
        """
        query = """
            SELECT ticket_id, title, status, priority, category,
                   created_by, created_at, updated_at
            FROM tickets
            WHERE ticket_id = %s
        """
        return self.db.execute_query(query, (ticket_id,), fetch='one')

    def create_ticket(
        self,
        title: str,
        created_by: str,
        priority: str = 'medium',
        category: str = 'other',
    ) -> int:
        """Create a new ticket.

        Args:
            title: Ticket title
            created_by: Email of the ticket creator
            priority: How urgent the ticket is
            category: What the ticket is about

        Returns:
            ID of the newly created ticket
        """
        query = """
            INSERT INTO tickets (title, status, priority, category, created_by)
            VALUES (%s, 'open', %s, %s, %s)
            RETURNING ticket_id
        """
        result = self.db.execute_query(
            query, (title, priority, category, created_by), fetch='one'
        )
        return result['ticket_id']

    def update_ticket_status(self, ticket_id: int, new_status: str) -> None:
        """Update the status of a ticket and stamp updated_at.

        Args:
            ticket_id: ID of the ticket to update
            new_status: New status value
        """
        query = """
            UPDATE tickets
            SET status = %s, updated_at = CURRENT_TIMESTAMP
            WHERE ticket_id = %s
        """
        self.db.execute_query(query, (new_status, ticket_id), fetch='none')

    def update_ticket_priority(self, ticket_id: int, new_priority: str) -> None:
        """Update the priority of a ticket and stamp updated_at.

        Args:
            ticket_id: ID of the ticket to update
            new_priority: New priority value
        """
        query = """
            UPDATE tickets
            SET priority = %s, updated_at = CURRENT_TIMESTAMP
            WHERE ticket_id = %s
        """
        self.db.execute_query(query, (new_priority, ticket_id), fetch='none')

    def delete_ticket(self, ticket_id: int) -> None:
        """Delete a ticket and its messages.

        The ``ticket_messages.ticket_id`` foreign key is ``ON DELETE CASCADE``,
        so the conversation goes with it.

        Args:
            ticket_id: ID of the ticket to delete
        """
        query = "DELETE FROM tickets WHERE ticket_id = %s"
        self.db.execute_query(query, (ticket_id,), fetch='none')

    def get_ticket_count_by_status(self) -> Dict[str, int]:
        """Get count of tickets grouped by status.

        Returns:
            Dictionary with status as key and count as value
        """
        query = """
            SELECT status, COUNT(*) as count
            FROM tickets
            GROUP BY status
        """
        results = self.db.execute_query(query, fetch='all')
        return {row['status']: row['count'] for row in results}

    def get_ticket_count_by_priority(self) -> Dict[str, int]:
        """Get count of unresolved tickets grouped by priority.

        Returns:
            Dictionary with priority as key and count as value
        """
        query = """
            SELECT priority, COUNT(*) as count
            FROM tickets
            WHERE status <> 'resolved'
            GROUP BY priority
        """
        results = self.db.execute_query(query, fetch='all')
        return {row['priority']: row['count'] for row in results}


class MessageRepository:
    """Repository for message-related database operations."""

    def __init__(self, db: DatabaseConnection):
        """Initialize the message repository.

        Args:
            db: Database connection instance
        """
        self.db = db

    def get_messages_for_ticket(self, ticket_id: int) -> List[Dict[str, Any]]:
        """Fetch all messages for a specific ticket.

        Args:
            ticket_id: ID of the ticket

        Returns:
            List of message dictionaries
        """
        query = """
            SELECT message_id, ticket_id, message_text, author, created_at
            FROM ticket_messages
            WHERE ticket_id = %s
            ORDER BY created_at ASC
        """
        return self.db.execute_query(query, (ticket_id,), fetch='all')

    def add_message(self, ticket_id: int, message_text: str, author: str) -> int:
        """Add a new message to a ticket.

        Args:
            ticket_id: ID of the ticket
            message_text: Content of the message
            author: Email of the message author

        Returns:
            ID of the newly created message
        """
        query = """
            INSERT INTO ticket_messages (ticket_id, message_text, author)
            VALUES (%s, %s, %s)
            RETURNING message_id
        """
        result = self.db.execute_query(
            query,
            (ticket_id, message_text, author),
            fetch='one'
        )
        return result['message_id']

    def get_message_count_for_ticket(self, ticket_id: int) -> int:
        """Get the number of messages for a ticket.

        Args:
            ticket_id: ID of the ticket

        Returns:
            Number of messages
        """
        query = """
            SELECT COUNT(*) as count
            FROM ticket_messages
            WHERE ticket_id = %s
        """
        result = self.db.execute_query(query, (ticket_id,), fetch='one')
        return result['count']


# The pool lives for the life of the server process, shared across sessions.
@st.cache_resource
def get_database_connection() -> DatabaseConnection:
    """Get the cached database connection manager.

    Returns:
        DatabaseConnection instance
    """
    return DatabaseConnection()


@st.cache_resource
def get_ticket_repository() -> TicketRepository:
    """Get cached ticket repository instance.

    Returns:
        TicketRepository instance
    """
    return TicketRepository(get_database_connection())


@st.cache_resource
def get_message_repository() -> MessageRepository:
    """Get cached message repository instance.

    Returns:
        MessageRepository instance
    """
    return MessageRepository(get_database_connection())


# Reads are cached briefly so a rerun triggered by a button click does not
# re-query Postgres. invalidate_reads() is called after every write.
@st.cache_data(ttl=app_config.cache_ttl, show_spinner=False)
def load_tickets() -> List[Dict[str, Any]]:
    """Load the ticket list.

    Returns:
        List of ticket dictionaries
    """
    return get_ticket_repository().get_all_tickets()


@st.cache_data(ttl=app_config.cache_ttl, show_spinner=False)
def load_ticket(ticket_id: int) -> Optional[Dict[str, Any]]:
    """Load a single ticket.

    Args:
        ticket_id: ID of the ticket

    Returns:
        Ticket dictionary or None
    """
    return get_ticket_repository().get_ticket_by_id(ticket_id)


@st.cache_data(ttl=app_config.cache_ttl, show_spinner=False)
def load_status_counts() -> Dict[str, int]:
    """Load ticket counts grouped by status.

    Returns:
        Dictionary of status to count
    """
    return get_ticket_repository().get_ticket_count_by_status()


@st.cache_data(ttl=app_config.cache_ttl, show_spinner=False)
def load_priority_counts() -> Dict[str, int]:
    """Load unresolved ticket counts grouped by priority.

    Returns:
        Dictionary of priority to count
    """
    return get_ticket_repository().get_ticket_count_by_priority()


@st.cache_data(ttl=app_config.cache_ttl, show_spinner=False)
def load_messages(ticket_id: int) -> List[Dict[str, Any]]:
    """Load the messages for a ticket.

    Args:
        ticket_id: ID of the ticket

    Returns:
        List of message dictionaries
    """
    return get_message_repository().get_messages_for_ticket(ticket_id)


def invalidate_reads() -> None:
    """Drop cached reads so the next render shows freshly written data."""
    load_tickets.clear()
    load_ticket.clear()
    load_status_counts.clear()
    load_priority_counts.clear()
    load_messages.clear()
