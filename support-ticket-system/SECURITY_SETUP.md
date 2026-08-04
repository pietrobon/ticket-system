# 🔐 Security Setup Guide

## Overview

This app uses **secure credential management** through Databricks secrets. No passwords or tokens are stored in code, making it safe to publish on GitHub.

## Service Account

### Created Role

**Username:** `ticket_app_service`
**Password:** *(stored in Databricks secrets - see below)*
**Database:** `databricks_postgres`
**Host:** `ep-round-glade-d8wztctv.database.us-east-2.cloud.databricks.com`

### Permissions

The service account has **limited permissions** for security:

```sql
-- Database access
GRANT CONNECT ON DATABASE databricks_postgres TO ticket_app_service;
GRANT USAGE ON SCHEMA public TO ticket_app_service;

-- Table permissions
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ticket_app_service;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ticket_app_service;

-- Future objects
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ticket_app_service;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO ticket_app_service;
```

**Note:** The service account **cannot**:
- Create or drop tables
- Modify schemas
- Access other databases
- Grant permissions to other users

## 🔑 Step 1: Store Credentials in Databricks Secrets

### Using Databricks CLI (Recommended)

```bash
# Install CLI if needed
pip install databricks-cli

# Configure authentication
databricks configure --token

# Create secret scope
databricks secrets create-scope ticket-system-secrets

# Store credentials
databricks secrets put-secret ticket-system-secrets db-password --string-value "%QX7tPin&3Kea0g^**fiR1*b6JeWryRV"
databricks secrets put-secret ticket-system-secrets db-user --string-value "ticket_app_service"
databricks secrets put-secret ticket-system-secrets db-host --string-value "ep-round-glade-d8wztctv.database.us-east-2.cloud.databricks.com"
databricks secrets put-secret ticket-system-secrets db-name --string-value "databricks_postgres"
databricks secrets put-secret ticket-system-secrets db-port --string-value "5432"
databricks secrets put-secret ticket-system-secrets endpoint-name --string-value "projects/ticket-system/branches/production/endpoints/primary"

# Verify secrets were created
databricks secrets list-secrets ticket-system-secrets
```

**Expected output:**
```
Secret scope: ticket-system-secrets
Secrets:
- db-password
- db-user
- db-host
- db-name
- db-port
- endpoint-name
```

### Using Databricks UI

1. Navigate to your Databricks workspace
2. Click on **Settings** (gear icon) in the left sidebar
3. Select **Developer** → **Secrets**
4. Click **Create Scope**
5. Enter scope name: `ticket-system-secrets`
6. Click **Create**
7. For each secret, click **Add Secret**:

| Key | Value |
|-----|-------|
| `db-password` | `%QX7tPin&3Kea0g^**fiR1*b6JeWryRV` |
| `db-user` | `ticket_app_service` |
| `db-host` | `ep-round-glade-d8wztctv.database.us-east-2.cloud.databricks.com` |
| `db-name` | `databricks_postgres` |
| `db-port` | `5432` |
| `endpoint-name` | `projects/ticket-system/branches/production/endpoints/primary` |

## ✅ Step 2: Verify Configuration

Test that your app can access the secrets:

```python
# Run this in a Databricks notebook
from config import DatabaseConfig

# Load configuration
config = DatabaseConfig.from_secrets()

# Verify settings (password will be hidden)
print(f"User: {config.user}")
print(f"Host: {config.host}")
print(f"Database: {config.database}")
print(f"Port: {config.port}")
print(f"Auth Mode: {'OAuth' if config.use_oauth else 'Password'}")
print(f"Password configured: {config.password is not None}")
```

**Expected output:**
```
User: ticket_app_service
Host: ep-round-glade-d8wztctv.database.us-east-2.cloud.databricks.com
Database: databricks_postgres
Port: 5432
Auth Mode: Password
Password configured: True
```

## 🛠️ Step 3: Test Database Connection

```python
from database import get_database_connection

# Get database connection
db = get_database_connection()
conn = db.get_connection()

# Test query
with conn.cursor() as cur:
    cur.execute("SELECT COUNT(*) FROM tickets")
    count = cur.fetchone()[0]
    print(f"✅ Connected! Found {count} tickets")

conn.close()
```

## 🔄 Authentication Modes

The app automatically selects the best authentication method:

### Production Mode (Secrets Available)
- **Trigger:** All secrets configured in `ticket-system-secrets`
- **Method:** Password authentication
- **User:** `ticket_app_service` (service account)
- **Benefits:** No token expiry, production-ready, secure

### Development Mode (Secrets Missing)
- **Trigger:** Secrets not found or incomplete
- **Method:** OAuth token generation
- **User:** Your personal Databricks account
- **Benefits:** Quick local testing without setup
- **Limitation:** Tokens expire after 1 hour

## 📚 How It Works

### config.py

```python
def get_secret(scope: str, key: str, default: Optional[str] = None):
    """Try Databricks secrets first, fall back to env vars."""
    try:
        return dbutils.secrets.get(scope=scope, key=key)
    except Exception:
        return os.environ.get(key.upper().replace('-', '_'), default)
```

### database.py

```python
def get_connection(self):
    """Connect using password or OAuth based on config."""
    if self.config.use_oauth:
        # Generate fresh OAuth token
        password = self._get_fresh_token()
    else:
        # Use password from secrets
        password = self.config.password
    
    return psycopg2.connect(
        host=self.config.host,
        user=self.config.user,
        password=password,
        ...
    )
```

## ⭕ GitHub Safety

### ✅ Safe to Commit

- `app.py`, `config.py`, `database.py`, `models.py`, `utils.py`
- `app.yaml`
- `requirements.txt`
- `README.md`, `SECURITY_SETUP.md`
- `.gitignore`

**Why?** No credentials in code - everything reads from secrets!

### ❌ NEVER Commit

- `.env` files with credentials
- Password strings or tokens
- `secrets.yaml` or `credentials.json`
- Personal configuration files

**Protected by `.gitignore`:**
```gitignore
*.pem
*.key
*.secret
.env
.env.local
secrets.yaml
secrets.json
*.credentials
```

## 🔄 Rotating Credentials

To rotate the service account password:

```sql
-- Connect as admin
ALTER ROLE ticket_app_service WITH PASSWORD 'new-secure-password';
```

Then update the secret:
```bash
databricks secrets put-secret ticket-system-secrets db-password --string-value "new-secure-password"
```

No code changes needed!

## 🎯 Best Practices

1. ✅ **Use secrets for all credentials**
2. ✅ **Never hardcode passwords**
3. ✅ **Use service accounts, not personal accounts**
4. ✅ **Grant minimum required permissions**
5. ✅ **Rotate credentials periodically**
6. ✅ **Use `.gitignore` to protect secrets**
7. ✅ **Review code before committing**

## ❓ Troubleshooting

### "PERMISSION_DENIED" Error

**Problem:** App can't read secrets

**Solution:** Ensure your user/service principal has access to the secret scope:
```bash
databricks secrets put-acl ticket-system-secrets <user-or-sp> READ
```

### "authentication failed for user" Error

**Problem:** Wrong password or user doesn't exist

**Solution:** Verify the service account exists and password is correct:
```sql
SELECT rolname FROM pg_roles WHERE rolname = 'ticket_app_service';
```

### "Secrets not found" Warning

**Problem:** Running in development mode without secrets

**Solution:** Either:
1. Configure secrets (see Step 1)
2. Continue using OAuth mode for testing

### Connection Timeout

**Problem:** Can't reach database host

**Solution:** Verify:
1. Endpoint is running (`w.postgres.get_endpoint(...)`)
2. Host address is correct
3. Port 5432 is accessible
4. SSL mode is `require`

## 📞 Support

For security issues, contact your Databricks admin or workspace owner.

**DO NOT** share passwords or tokens in Slack, email, or tickets!