"""Database connection and operations for the Support Ticket System.

This module handles all database interactions including connection management,
CRUD operations for tickets and messages, and query execution.
"""

import psycopg2
from psycopg2.extras import RealDictCursor
from typing import List, Optional, Dict, Any
from datetime import datetime
import streamlit as st
from databricks.sdk import WorkspaceClient

from config import db_config


class DatabaseConnection:
    """Manages database connections with OAuth or password authentication.
    
    Supports two authentication modes:
    1. Password authentication (production): Uses service account credentials
       from Databricks secrets
    2. OAuth authentication (development): Uses short-lived OAuth tokens
       generated from Databricks workspace credentials
    """
    
    def __init__(self):
        """Initialize the database connection manager."""
        self.config = db_config
        self._connection = None
        
    def _get_fresh_token(self) -> str:
        """Generate a fresh OAuth token from Databricks.
        
        Returns:
            str: Fresh OAuth access token
        """
        w = WorkspaceClient()
        cred = w.postgres.generate_database_credential(
            endpoint=self.config.endpoint_name
        )
        return cred.token
    
    def get_connection(self):
        """Get a database connection with appropriate authentication.
        
        Uses password authentication if credentials are configured,
        otherwise falls back to OAuth token generation.
        
        Returns:
            psycopg2.connection: Active database connection
        """
        # Determine authentication method
        if self.config.use_oauth:
            # OAuth mode: generate fresh token
            password = self._get_fresh_token()
        else:
            # Password mode: use stored password from secrets
            password = self.config.password
        
        conn = psycopg2.connect(
            host=self.config.host,
            database=self.config.database,
            user=self.config.user,
            password=password,
            port=self.config.port,
            sslmode="require"
        )
        return conn
    
    def execute_query(
        self, 
        query: str, 
        params: tuple = None,
        fetch: str = 'all'
    ) -> Optional[List[Dict[str, Any]]]:
        """Execute a database query and return results.
        
        Args:
            query: SQL query string
            params: Query parameters
            fetch: 'all', 'one', or 'none'
        
        Returns:
            Query results as list of dictionaries, or None for non-SELECT queries
        """
        conn = self.get_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(query, params or ())
                
                if fetch == 'all':
                    return [dict(row) for row in cur.fetchall()]
                elif fetch == 'one':
                    row = cur.fetchone()
                    return dict(row) if row else None
                else:
                    conn.commit()
                    return None
        finally:
            conn.close()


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
            SELECT ticket_id, title, status, created_by, created_at
            FROM tickets
            ORDER BY created_at DESC
        """
        return self.db.execute_query(query, fetch='all')
    
    def get_ticket_by_id(self, ticket_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a single ticket by ID.
        
        Args:
            ticket_id: ID of the ticket to fetch
        
        Returns:
            Ticket dictionary or None if not found
        """
        query = """
            SELECT ticket_id, title, status, created_by, created_at
            FROM tickets
            WHERE ticket_id = %s
        """
        return self.db.execute_query(query, (ticket_id,), fetch='one')
    
    def create_ticket(self, title: str, created_by: str) -> int:
        """Create a new ticket.
        
        Args:
            title: Ticket title
            created_by: Email of the ticket creator
        
        Returns:
            ID of the newly created ticket
        """
        query = """
            INSERT INTO tickets (title, status, created_by)
            VALUES (%s, 'open', %s)
            RETURNING ticket_id
        """
        result = self.db.execute_query(query, (title, created_by), fetch='one')
        return result['ticket_id']
    
    def update_ticket_status(self, ticket_id: int, new_status: str) -> None:
        """Update the status of a ticket.
        
        Args:
            ticket_id: ID of the ticket to update
            new_status: New status value
        """
        query = """
            UPDATE tickets
            SET status = %s
            WHERE ticket_id = %s
        """
        self.db.execute_query(query, (new_status, ticket_id), fetch='none')
    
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


# Initialize cached database components
@st.cache_resource
def get_database_connection() -> DatabaseConnection:
    """Get cached database connection instance.
    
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
    db = get_database_connection()
    return TicketRepository(db)


@st.cache_resource
def get_message_repository() -> MessageRepository:
    """Get cached message repository instance.
    
    Returns:
        MessageRepository instance
    """
    db = get_database_connection()
    return MessageRepository(db)