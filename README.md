# ticket-system

A support ticket system built for the *Rise of the AI Data Engineer* bootcamp.
It runs as a **Databricks App** (Streamlit) backed by **Lakebase Postgres**.

Users file tickets, discuss them in a threaded conversation, set priority and
category, move them through open → in progress → resolved, and delete them with
a confirmation step.

## Repository layout

```
.
├── databricks.yml            # Asset bundle: the app and its Lakebase resource
└── support-ticket-system/    # The application
    ├── app.py                # Streamlit UI: list, detail, dialogs
    ├── config.py             # Environment-driven configuration
    ├── database.py           # Connection pool + ticket/message repositories
    ├── models.py             # Ticket, Message, status and priority types
    ├── utils.py              # Validation and shared UI components
    ├── app.yaml              # Databricks Apps runtime config
    ├── requirements.txt      # Pinned dependencies
    ├── .streamlit/           # Theme
    └── sql/                  # Schema migrations
```

`support-ticket-system/README.md` has the detail: schema, deployment steps and
architecture. `support-ticket-system/SECURITY_SETUP.md` covers the credential
model.

## How it works

The app holds **no database credential**. Lakebase is attached to the app as a
`postgres` resource, so Databricks provisions a Postgres role for the app's
service principal and injects the connection settings. At connection time the
app mints a short-lived OAuth token for its own identity and uses it as the
password. Nothing is stored in code, in this repo, or in a secret scope.

The signed-in Databricks user is taken from the request headers, so ticket
authorship cannot be spoofed.

## Running it

Deploy to a workspace:

```bash
databricks sync ./support-ticket-system \
  "/Workspace/Users/<your-email>/ticket-system/support-ticket-system" \
  --profile <PROFILE>

databricks apps deploy support-ticket-system \
  --source-code-path "/Workspace/Users/<your-email>/ticket-system/support-ticket-system" \
  --profile <PROFILE>
```

The Lakebase database must be attached to the app as a `postgres` resource
first — see `databricks.yml` for the declaration, and `SECURITY_SETUP.md` for
the grants the service principal needs on existing tables.

Run it locally against the same database by exporting `PGHOST`, `PGDATABASE`,
`PGUSER`, `PGPORT` and `LAKEBASE_ENDPOINT`, then `streamlit run app.py`.
Authentication uses your own Databricks CLI profile.

## Notes

- Free Edition stops app compute when the workspace idles. Restarting
  redeploys and **reinstalls dependencies**, so unpinned versions can change
  underneath you — dependencies are pinned in `requirements.txt` for that
  reason.
- After deploying, confirm the running code is what you expect. A successful
  deployment only means the container started:
  `databricks apps logs support-ticket-system --profile <PROFILE>`

## License

Apache 2.0 — see [LICENSE](LICENSE).
