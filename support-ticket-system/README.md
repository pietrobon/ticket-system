# Support Ticket System

A support ticket management system built with Streamlit and backed by Databricks Lakebase Postgres, deployed as a Databricks App.

## 🎯 Features

* **View All Tickets** - Browse all support tickets with status badges
* **Create Tickets** - Submit new support requests with initial messages
* **Ticket Details** - View full ticket history and conversation thread
* **Status Management** - Update ticket status (open, in_progress, resolved); every change stamps `updated_at`
* **Priority & Category** - Classify tickets (low/medium/high/urgent, and access/data/dashboard/performance/billing/other)
* **Filtering & Search** - Filter by status, priority and category, or search by title and reporter
* **Delete with Confirmation** - Deleting a ticket requires confirming in a modal that names the ticket and its message count
* **Message Threading** - Add messages to tickets for collaborative support
* **Statistics** - Ticket counts by status, plus an unresolved-by-priority breakdown
* **Authenticated Identity** - The author is taken from the Databricks-authenticated user, not typed in
* **Beautiful UI** - Gradient background, status badges, and clean cards

## 📚 Project Structure

This application follows Databricks best practices with clear separation of concerns:

```
support-ticket-system/
├── app.py              # Main Streamlit application
├── config.py           # Configuration management
├── database.py         # Database connection and repositories
├── models.py           # Data models (Ticket, Message, etc.)
├── utils.py            # UI utilities and helpers
├── app.yaml            # Databricks App configuration
├── .streamlit/         # Theme (config.toml)
├── sql/                # Schema migrations
├── requirements.txt    # Python dependencies
└── README.md           # This file
```

### File Responsibilities

* **app.py** - Main application entry point, page routing, and UI rendering
* **config.py** - Environment-based configuration for database and app settings
* **database.py** - Database connection management with OAuth token refresh, repository pattern for tickets and messages
* **models.py** - Data classes (Ticket, Message, TicketStats) with business logic
* **utils.py** - Reusable UI components, validation functions, and styling
* **app.yaml** - Databricks Apps runtime configuration (command and env only)
* **../databricks.yml** - Asset bundle: app definition and its Lakebase resource
* **requirements.txt** - Python package dependencies

## 💾 Database Schema

The application uses two related tables in Lakebase Postgres:

### tickets
```sql
CREATE TABLE tickets (
    ticket_id  SERIAL PRIMARY KEY,
    title      VARCHAR(255) NOT NULL,
    status     VARCHAR(50)  NOT NULL CHECK (status IN ('open', 'in_progress', 'resolved')),
    priority   VARCHAR(20)  NOT NULL DEFAULT 'medium'
                            CHECK (priority IN ('low', 'medium', 'high', 'urgent')),
    category   VARCHAR(50)  NOT NULL DEFAULT 'other',
    created_by VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_tickets_status ON tickets (status);
```

`updated_at` is stamped by the app whenever the status or priority changes.
Migrations live in `sql/`; apply them with the endpoint credentials before deploying
code that depends on them.

### ticket_messages
```sql
CREATE TABLE ticket_messages (
    message_id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    message_text TEXT NOT NULL,
    author VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_ticket_messages_ticket_id ON ticket_messages (ticket_id);
```

Deleting a ticket cascades to its messages via the foreign key.

## 🚀 Deployment

### Prerequisites

1. Databricks workspace with Apps enabled
2. Lakebase project named `ticket-system`
3. Database tables created (see Database Schema above)

### Deploy the App

```bash
databricks sync ./support-ticket-system \
  "/Workspace/Users/<your-email>/ticket-system/support-ticket-system" --profile <PROFILE>

databricks apps deploy support-ticket-system \
  --source-code-path "/Workspace/Users/<your-email>/ticket-system/support-ticket-system" \
  --profile <PROFILE>
```

The Lakebase database must be attached to the app as a `postgres` resource —
see `../databricks.yml` for the declaration, and `SECURITY_SETUP.md` for the
grants the app's service principal needs on existing tables.

`databricks.yml` describes the same app as an asset bundle, which is the
reproducible way to deploy it. Note that adopting the bundle for the *existing*
app means recreating it: bundles can only create apps they own, and a new app
gets a new service principal, so the Postgres grants must be reapplied.

### Environment Variables

The following environment variables are automatically set by Databricks Apps when using Lakebase resources:

* `PGHOST` - Database host
* `PGDATABASE` - Database name
* `PGUSER` - Database user
* `PGPORT` - Database port
* `DATABRICKS_APP_PORT` - Port for the app to listen on

## 🛠️ Development

### Architecture Patterns

This application follows several best practices:

1. **Repository Pattern** - `database.py` implements repositories (TicketRepository, MessageRepository) for clean data access
2. **Data Models** - `models.py` defines typed data classes with business logic
3. **Configuration Management** - `config.py` centralizes all configuration with environment variable support
4. **Separation of Concerns** - UI logic (utils.py), business logic (models.py), and data access (database.py) are cleanly separated
5. **Validation** - Input validation is centralized in `utils.py`
6. **Connection Pooling** - A `ThreadedConnectionPool` held in `@st.cache_resource`, shared across sessions
7. **OAuth Token Refresh** - The pool is rebuilt every 45 minutes, before the one-hour Lakebase token expires
8. **Read Caching** - `@st.cache_data` keeps reruns from re-querying Postgres; caches are cleared after writes

### Code Organization

* **Presentation Layer** - `app.py`, `utils.py`
* **Business Layer** - `models.py`
* **Data Access Layer** - `database.py`
* **Configuration Layer** - `config.py`

## 📝 Sample Data

The database includes sample tickets with:
* Multiple ticket statuses (open, in_progress, resolved)
* Various ticket creators
* Message threads for each ticket

## 🔒 Security

* No stored credentials — connections use short-lived OAuth tokens minted for
  the app's service principal
* SSL-required database connections
* Author identity comes from the Databricks-authenticated user
  (`X-Forwarded-Email`), not from user input
* Input validation for titles and messages
* SQL injection protection via parameterized queries
* Errors are logged server-side; stack traces are never rendered in the browser

See `SECURITY_SETUP.md` for the full credential model.

## 🧑‍💻 Authors

Built for the Databricks Lakebase AI Support App Boot Camp - Day 1 Homework

## 📜 License

This project is for educational purposes as part of the Databricks boot camp.