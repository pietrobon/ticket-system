"""Configuration management for the Support Ticket System.

This module handles all configuration settings, including database connection
parameters and environment-specific variables. Credentials are read from
Databricks secrets (production) or environment variables (local development).
"""

import os
from dataclasses import dataclass
from typing import Optional


def get_secret(scope: str, key: str, default: Optional[str] = None) -> Optional[str]:
    """Safely retrieve a secret from Databricks secrets.
    
    Args:
        scope: Secret scope name
        key: Secret key name
        default: Default value if secret not found
    
    Returns:
        Secret value or default
    """
    try:
        # Try to import dbutils (available in Databricks runtime)
        from pyspark.dbutils import DBUtils
        from pyspark.sql import SparkSession
        
        spark = SparkSession.builder.getOrCreate()
        dbutils = DBUtils(spark)
        return dbutils.secrets.get(scope=scope, key=key)
    except Exception:
        # Fall back to environment variable (for local development)
        return os.environ.get(key.upper().replace('-', '_'), default)


@dataclass
class DatabaseConfig:
    """Database configuration settings."""
    
    host: str
    database: str
    user: str
    password: Optional[str]
    port: int
    endpoint_name: str
    use_oauth: bool
    
    @classmethod
    def from_secrets(cls, scope: str = 'ticket-system-secrets') -> 'DatabaseConfig':
        """Create configuration from Databricks secrets.
        
        Reads credentials from secrets (production) or falls back to
        environment variables (local development).
        
        Args:
            scope: Databricks secret scope name
        
        Returns:
            DatabaseConfig instance
        """
        # Try to get password from secrets - if present, use password auth
        password = get_secret(scope, 'db-password')
        use_oauth = password is None
        
        return cls(
            host=get_secret(scope, 'db-host', 'localhost'),
            database=get_secret(scope, 'db-name', 'databricks_postgres'),
            user=get_secret(scope, 'db-user', 'postgres'),
            password=password,
            port=int(get_secret(scope, 'db-port', '5432')),
            endpoint_name=get_secret(
                scope,
                'endpoint-name',
                'projects/ticket-system/branches/production/endpoints/primary'
            ),
            use_oauth=use_oauth
        )
    
    @classmethod
    def from_env(cls) -> 'DatabaseConfig':
        """Alias for from_secrets() for backward compatibility.
        
        Returns:
            DatabaseConfig instance
        """
        return cls.from_secrets()


@dataclass
class AppConfig:
    """Application-wide configuration settings."""
    
    page_title: str = "Support Ticket System"
    page_icon: str = "🎫"
    layout: str = "wide"
    initial_sidebar_state: str = "expanded"
    
    # Status options
    ticket_statuses: tuple = ('open', 'in_progress', 'resolved')
    
    # UI settings
    tickets_per_page: int = 20
    max_message_length: int = 5000
    

# Global configuration instances
db_config = DatabaseConfig.from_env()
app_config = AppConfig()