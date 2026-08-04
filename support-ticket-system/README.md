# Support Ticket System

A beautiful, production-ready support ticket management system built with Streamlit and backed by Databricks Lakebase Postgres.

## 🎯 Features

* **View All Tickets** - Browse all support tickets with status badges
* **Create Tickets** - Submit new support requests with initial messages
* **Ticket Details** - View full ticket history and conversation thread
* **Status Management** - Update ticket status (open, in_progress, resolved)
* **Message Threading** - Add messages to tickets for collaborative support
* **Real-time Stats** - Dashboard showing ticket counts by status
* **Email Validation** - Ensures valid user identification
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
├── requirements.txt    # Python dependencies
└── README.md           # This file
```

### File Responsibilities

* **app.py** - Main application entry point, page routing, and UI rendering
* **config.py** - Environment-based configuration for database and app settings
* **database.py** - Database connection management with OAuth token refresh, repository pattern for tickets and messages
* **models.py** - Data classes (Ticket, Message, TicketStats) with business logic
* **utils.py** - Reusable UI components, validation functions, and styling
* **app.yaml** - Databricks Apps configuration (command, resources)
* **requirements.txt** - Python package dependencies

## 💾 Database Schema

The application uses two related tables in Lakebase Postgres:

### tickets
```sql
CREATE TABLE tickets (
    ticket_id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL,
    created_by VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### ticket_messages
```sql
CREATE TABLE ticket_messages (
    message_id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    message_text TEXT NOT NULL,
    author VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

## 🚀 Deployment

### Prerequisites

1. Databricks workspace with Apps enabled
2. Lakebase project named `ticket-system`
3. Database tables created (see Database Schema above)

### Deploy the App

```bash
# From the Databricks CLI
apps deploy support-ticket-system --source-code-path /Workspace/Users/<your-email>/ticket-system/support-ticket-system
```

Or use the Databricks Apps UI to deploy from this workspace folder.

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
6. **Connection Pooling** - Uses Streamlit's `@st.cache_resource` for efficient connection reuse
7. **OAuth Token Refresh** - Automatic token refresh for Lakebase authentication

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

* OAuth-based authentication with automatic token refresh
* SSL-required database connections
* Email validation for user identification
* Input validation and sanitization
* SQL injection protection via parameterized queries

## 🧑‍💻 Authors

Built for the Databricks Lakebase AI Support App Boot Camp - Day 1 Homework

## 📜 License

This project is for educational purposes as part of the Databricks boot camp.