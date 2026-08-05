# 🔐 Security Setup

## Credential model

The app holds **no credential at all**. There is no password in the code, in
the repo, or in a Databricks secret scope.

Instead, the Lakebase database is attached to the app as a `postgres` resource
(declared in [`../databricks.yml`](../databricks.yml)). Databricks then:

1. creates a Postgres role for the app's **service principal**;
2. injects `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGSSLMODE` and
   `PGAPPNAME` into the app process at deploy time.

At connection time the app mints a **short-lived OAuth token** (valid one hour)
for its own identity and uses it as the Postgres password:

```python
token = WorkspaceClient().postgres.generate_database_credential(
    endpoint=endpoint_path
).token
```

`database.py` rebuilds its connection pool every 45 minutes so no connection is
ever opened with a token that is about to expire, and retries once on
`OperationalError` to cover token expiry, recycled connections, and the
endpoint waking from scale-to-zero.

**Note:** Databricks injects `PGHOST` but not `LAKEBASE_ENDPOINT`, and the
endpoint resource path is what mints tokens. `config.py` resolves it by listing
the project's endpoints and matching on hostname.

## Granting the app access to existing tables

A service principal with `CAN_CONNECT_AND_CREATE` can create its own objects
but has no rights on tables that already exist. Because `tickets` and
`ticket_messages` were created by a user, the SP role needs explicit grants.

Run as the table owner (get the client ID from
`databricks apps get support-ticket-system` → `service_principal_client_id`,
and confirm the connecting role with
`SELECT usename FROM pg_stat_activity WHERE application_name = 'support-ticket-system'`):

```sql
GRANT USAGE ON SCHEMA public TO "<SP_ROLE>";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "<SP_ROLE>";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "<SP_ROLE>";

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "<SP_ROLE>";
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO "<SP_ROLE>";
```

These grants have already been applied to the current app SP.

## User identity

Databricks Apps authenticates every visitor and forwards their identity in the
`X-Forwarded-Email` header. The app reads that header (`utils.get_current_user`)
and shows the field read-only, so a user cannot file a ticket or post a message
as someone else. The editable field only appears in local development, where
the header is absent.

## What must never go in this repo

- Passwords, tokens, connection strings, `.pem`/`.key` files
- `secrets.yaml`, `secrets.json`, `credentials.json`, `.env`

`.gitignore` covers the usual filenames, but it cannot protect against a
credential pasted into a Markdown file — that is exactly how the previous
version of this document leaked a live database password.

## Incident: leaked service-account password

An earlier revision of this file contained the plaintext password for the
`ticket_app_service` Postgres role, and it was pushed to
`github.com/pietrobon/ticket-system`. Remediation:

- ✅ The app no longer uses password auth — it uses OAuth as described above.
- ✅ The `ticket_app_service` role was dropped, so the leaked password grants
  nothing.
- ✅ The `ticket-system-secrets` secret scope was deleted.
- ⏳ **The password is still in git history** (commit `ed4a42d`). Removing it
  requires rewriting history and force-pushing:

  ```bash
  git filter-repo --path support-ticket-system/SECURITY_SETUP.md --invert-paths
  git push --force origin main
  ```

  Deleting and recreating the GitHub repository is the simpler alternative.

## Verifying the setup

```bash
databricks apps get support-ticket-system --profile <PROFILE>   # resources → postgres
databricks apps logs support-ticket-system --profile <PROFILE>  # "Opened Lakebase connection pool to …"
```
