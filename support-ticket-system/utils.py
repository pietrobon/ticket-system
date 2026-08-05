"""Utility functions and UI components for the Support Ticket System.

Rendering leans on Streamlit's native primitives — bordered containers,
badges, chat messages — and on the theme in ``.streamlit/config.toml``, rather
than on injected CSS.
"""

import logging
import re
from datetime import datetime, timezone
from typing import Optional

import streamlit as st

from models import Message, Ticket, TicketPriority, TicketStatus

logger = logging.getLogger(__name__)


def get_current_user() -> Optional[str]:
    """Get the signed-in user's email from the Databricks Apps proxy.

    Databricks Apps authenticates the user and forwards their identity in
    request headers, so the app never has to trust a self-declared address.
    Returns None when running outside Databricks (local development).

    Returns:
        The authenticated user's email, or None if unavailable
    """
    try:
        headers = st.context.headers or {}
    except Exception:
        return None

    for header in ("X-Forwarded-Email", "X-Forwarded-Preferred-Username"):
        value = headers.get(header)
        if value:
            return value
    return None


def display_name(email: str) -> str:
    """Turn an email address into a readable name.

    Args:
        email: Email address

    Returns:
        A capitalised name derived from the local part of the address
    """
    local = (email or "").split("@")[0]
    return " ".join(part.capitalize() for part in re.split(r"[._-]+", local) if part)


def relative_time(moment: datetime) -> str:
    """Describe how long ago something happened.

    Postgres stores these columns as naive ``TIMESTAMP`` in UTC, so a naive
    value is read as UTC rather than as the server's local time — otherwise
    everything looks like it happened "just now" outside UTC.

    Args:
        moment: The timestamp to describe

    Returns:
        A short human-readable string such as "3h ago"
    """
    if moment is None:
        return ""

    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)

    seconds = (datetime.now(timezone.utc) - moment).total_seconds()

    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    if seconds < 604800:
        return f"{int(seconds // 86400)}d ago"
    return moment.strftime("%d %b %Y")


def validate_email(email: str) -> bool:
    """Validate email address format.

    Args:
        email: Email address to validate

    Returns:
        True if email is valid
    """
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email or "") is not None


def validate_ticket_title(title: str) -> tuple[bool, Optional[str]]:
    """Validate ticket title.

    Args:
        title: Ticket title to validate

    Returns:
        Tuple of (is_valid, error_message)
    """
    cleaned = (title or "").strip()

    if not cleaned:
        return False, "Give the ticket a title so people can recognise it in the list."

    if len(cleaned) < 5:
        return False, (
            f"The title is only {len(cleaned)} characters — use at least 5 "
            "so it describes the problem."
        )

    if len(cleaned) > 255:
        return False, (
            f"The title is {len(cleaned)} characters, {len(cleaned) - 255} over the "
            "255 limit. Put the detail in the description instead."
        )

    return True, None


def validate_message(message: str, max_length: int = 5000) -> tuple[bool, Optional[str]]:
    """Validate message content.

    Args:
        message: Message text to validate
        max_length: Maximum allowed length

    Returns:
        Tuple of (is_valid, error_message)
    """
    cleaned = (message or "").strip()

    if not cleaned:
        return False, "The message is empty — write something before sending."

    if len(cleaned) > max_length:
        return False, (
            f"The message is {len(cleaned)} characters, "
            f"{len(cleaned) - max_length} over the {max_length} limit."
        )

    return True, None


def show_errors(errors: list[str]) -> None:
    """Show every validation problem at once instead of one at a time.

    Args:
        errors: Messages to display
    """
    if len(errors) == 1:
        show_error(errors[0])
    elif errors:
        show_error(
            "Please fix the following:\n"
            + "\n".join(f"- {error}" for error in errors)
        )


def render_status_badge(status: str) -> None:
    """Render a coloured status badge.

    Args:
        status: Status string
    """
    try:
        status_enum = TicketStatus.from_string(status)
        st.badge(
            status_enum.display_name(),
            icon=status_enum.icon(),
            color=status_enum.badge_color(),
        )
    except ValueError:
        st.badge(status, color="gray")


def render_priority_badge(priority: str) -> None:
    """Render a coloured priority badge.

    Args:
        priority: Priority string
    """
    try:
        priority_enum = TicketPriority.from_string(priority)
        st.badge(
            priority_enum.display_name(),
            icon=priority_enum.icon(),
            color=priority_enum.badge_color(),
        )
    except ValueError:
        st.badge(priority, color="gray")


def render_ticket_card(ticket: Ticket) -> bool:
    """Render one ticket as a bordered card.

    Args:
        ticket: Ticket object to render

    Returns:
        True if the user asked to open this ticket
    """
    with st.container(border=True):
        details, badges, action = st.columns([6, 2, 1.4], vertical_alignment="center")

        with details:
            st.markdown(f"**{ticket.title}**")
            st.caption(
                f"#{ticket.ticket_id} · {ticket.category.title()} · "
                f"{display_name(ticket.created_by)} · "
                f"{relative_time(ticket.created_at)}"
            )

        with badges:
            render_status_badge(ticket.status)
            render_priority_badge(ticket.priority)

        with action:
            return st.button(
                "Open",
                key=f"open_{ticket.ticket_id}",
                icon=":material/arrow_forward:",
                width="stretch",
            )


def render_message(message: Message, requester: str) -> None:
    """Render one message in the conversation thread.

    Args:
        message: Message object to render
        requester: Email of the person who opened the ticket, used to decide
            which side of the conversation the message belongs to
    """
    is_requester = message.author == requester
    with st.chat_message(
        "user" if is_requester else "assistant",
        avatar=":material/person:" if is_requester else ":material/support_agent:",
    ):
        header, timestamp = st.columns([3, 1], vertical_alignment="bottom")
        with header:
            st.markdown(f"**{display_name(message.author)}**")
        with timestamp:
            st.caption(relative_time(message.created_at))
        st.markdown(message.message_text)


def render_empty_state(icon: str, title: str, hint: str) -> None:
    """Render a friendly placeholder when there is nothing to show.

    Args:
        icon: Material icon token
        title: Headline
        hint: Supporting line
    """
    with st.container(border=True):
        st.markdown(f"### {icon} {title}")
        st.caption(hint)


def init_session_state() -> None:
    """Initialize Streamlit session state variables."""
    if 'selected_ticket' not in st.session_state:
        st.session_state.selected_ticket = None

    if 'view_mode' not in st.session_state:
        st.session_state.view_mode = 'list'

    if 'user_email' not in st.session_state:
        st.session_state.user_email = get_current_user() or ""

    if 'status_filter' not in st.session_state:
        st.session_state.status_filter = "All"

    if 'search' not in st.session_state:
        st.session_state.search = ""

    if 'priority_filter' not in st.session_state:
        st.session_state.priority_filter = "All"

    if 'category_filter' not in st.session_state:
        st.session_state.category_filter = "All"


def show_error(message: str) -> None:
    """Display an error message.

    Args:
        message: Error message to display
    """
    st.error(message, icon=":material/error:")


def report_error(message: str, error: Exception) -> None:
    """Log an exception server-side and show the user a safe message.

    Stack traces can expose hostnames, roles and query structure, so they go to
    the app logs (``databricks apps logs <app>``) and never to the browser.

    Args:
        message: User-facing description of what failed
        error: The exception to log
    """
    logger.exception("%s: %s", message, error)
    show_error(f"{message}. The details were written to the app logs.")


def show_success(message: str) -> None:
    """Display a success message.

    Args:
        message: Success message to display
    """
    st.success(message, icon=":material/check_circle:")


def show_info(message: str) -> None:
    """Display an info message.

    Args:
        message: Info message to display
    """
    st.info(message, icon=":material/info:")
