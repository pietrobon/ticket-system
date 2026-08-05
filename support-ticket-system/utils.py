"""Utility functions and UI components for the Support Ticket System.

This module provides reusable utility functions for UI rendering,
validation, and common operations.
"""

import logging
import streamlit as st
import re
from typing import Optional
from models import Ticket, Message, TicketStatus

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


def validate_email(email: str) -> bool:
    """Validate email address format.
    
    Args:
        email: Email address to validate
    
    Returns:
        True if email is valid
    """
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


def validate_ticket_title(title: str) -> tuple[bool, Optional[str]]:
    """Validate ticket title.
    
    Args:
        title: Ticket title to validate
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not title or not title.strip():
        return False, "Title cannot be empty"
    
    if len(title) < 5:
        return False, "Title must be at least 5 characters"
    
    if len(title) > 255:
        return False, "Title must be less than 255 characters"
    
    return True, None


def validate_message(message: str, max_length: int = 5000) -> tuple[bool, Optional[str]]:
    """Validate message content.
    
    Args:
        message: Message text to validate
        max_length: Maximum allowed length
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not message or not message.strip():
        return False, "Message cannot be empty"
    
    if len(message) > max_length:
        return False, f"Message must be less than {max_length} characters"
    
    return True, None


def render_status_badge(status: str) -> str:
    """Render a status badge HTML.
    
    Args:
        status: Status string
    
    Returns:
        HTML string for the status badge
    """
    try:
        status_enum = TicketStatus.from_string(status)
        css_class = status_enum.css_class()
        display_name = status_enum.display_name()
    except ValueError:
        css_class = "status-unknown"
        display_name = status
    
    return f'<div class="status-badge {css_class}">{display_name}</div>'


def render_ticket_card(ticket: Ticket, show_details_button: bool = True) -> None:
    """Render a ticket card in the UI.
    
    Args:
        ticket: Ticket object to render
        show_details_button: Whether to show the details button
    """
    with st.container():
        col1, col2, col3 = st.columns([3, 1, 1])
        
        with col1:
            st.markdown(f"### {ticket.title}")
            st.markdown(f"**Created by:** {ticket.created_by}")
            st.markdown(f"**Date:** {ticket.formatted_date}")
        
        with col2:
            st.markdown(
                render_status_badge(ticket.status), 
                unsafe_allow_html=True
            )
        
        with col3:
            if show_details_button:
                if st.button("View Details", key=f"view_{ticket.ticket_id}"):
                    st.session_state.selected_ticket = ticket.ticket_id
                    st.session_state.view_mode = 'detail'
                    st.rerun()
        
        st.markdown("---")


def render_message_bubble(message: Message) -> None:
    """Render a message bubble in the UI.
    
    Args:
        message: Message object to render
    """
    # Apply special styling for support messages
    bubble_class = "message-bubble"
    if message.is_from_support():
        bubble_class += " message-support"
    
    with st.container():
        st.markdown(f'<div class="{bubble_class}">', unsafe_allow_html=True)
        st.markdown(
            f'<div class="message-author">{message.author}</div>', 
            unsafe_allow_html=True
        )
        st.markdown(message.message_text)
        st.markdown(
            f'<div class="message-time">{message.formatted_timestamp}</div>', 
            unsafe_allow_html=True
        )
        st.markdown('</div>', unsafe_allow_html=True)
        st.markdown("")


def init_session_state() -> None:
    """Initialize Streamlit session state variables."""
    if 'selected_ticket' not in st.session_state:
        st.session_state.selected_ticket = None
    
    if 'view_mode' not in st.session_state:
        st.session_state.view_mode = 'list'
    
    if 'user_email' not in st.session_state:
        st.session_state.user_email = get_current_user() or ""


def load_custom_css() -> None:
    """Load custom CSS styling for the application."""
    st.markdown("""
    <style>
        .stApp {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        }
        .main-header {
            font-size: 3rem;
            font-weight: bold;
            text-align: center;
            color: white;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
            padding: 1rem 0;
            margin-bottom: 2rem;
        }
        .status-badge {
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 20px;
            font-size: 0.875rem;
            font-weight: 600;
            text-transform: uppercase;
            text-align: center;
        }
        .status-open {
            background-color: #3b82f6;
            color: white;
        }
        .status-in_progress {
            background-color: #f59e0b;
            color: white;
        }
        .status-resolved {
            background-color: #10b981;
            color: white;
        }
        .message-bubble {
            background: #f3f4f6;
            border-radius: 10px;
            padding: 1rem;
            margin: 0.5rem 0;
            border-left: 4px solid #667eea;
        }
        .message-bubble.message-support {
            background: #e0e7ff;
            border-left: 4px solid #3b82f6;
        }
        .message-author {
            font-weight: 600;
            color: #667eea;
            margin-bottom: 0.25rem;
        }
        .message-time {
            font-size: 0.75rem;
            color: #6b7280;
            margin-top: 0.5rem;
        }
        .stat-card {
            background: white;
            border-radius: 10px;
            padding: 1rem;
            margin: 0.5rem 0;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .section-header {
            color: white;
            font-size: 1.5rem;
            font-weight: 600;
            margin: 1.5rem 0 1rem 0;
        }
    </style>
    """, unsafe_allow_html=True)


def show_error(message: str) -> None:
    """Display an error message.
    
    Args:
        message: Error message to display
    """
    st.error(f"⚠️ {message}")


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
    st.success(f"✅ {message}")


def show_info(message: str) -> None:
    """Display an info message.
    
    Args:
        message: Info message to display
    """
    st.info(f"📌 {message}")
