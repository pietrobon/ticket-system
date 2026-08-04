"""Support Ticket System - Main Application.

A Databricks App for managing support tickets backed by Lakebase Postgres.
"""

import streamlit as st
from typing import Optional

from config import app_config
from database import get_ticket_repository, get_message_repository
from models import Ticket, Message, TicketStats
from utils import (
    init_session_state,
    load_custom_css,
    render_ticket_card,
    render_message_bubble,
    validate_email,
    validate_ticket_title,
    validate_message,
    show_error,
    show_success,
    show_info
)

# Configure the page
st.set_page_config(
    page_title=app_config.page_title,
    page_icon=app_config.page_icon,
    layout=app_config.layout,
    initial_sidebar_state=app_config.initial_sidebar_state
)

# Initialize session state and load CSS
init_session_state()
load_custom_css()

# Get repository instances
ticket_repo = get_ticket_repository()
message_repo = get_message_repository()


def render_sidebar():
    """Render the sidebar with navigation and stats."""
    with st.sidebar:
        st.markdown("### 📋 Navigation")
        
        if st.button("🏠 All Tickets", use_container_width=True):
            st.session_state.view_mode = 'list'
            st.session_state.selected_ticket = None
            st.rerun()
        
        if st.button("➕ Create New Ticket", use_container_width=True):
            st.session_state.view_mode = 'create'
            st.rerun()
        
        st.markdown("---")
        st.markdown("### 📊 Quick Stats")
        
        try:
            status_counts = ticket_repo.get_ticket_count_by_status()
            stats = TicketStats.from_status_dict(status_counts)
            
            st.metric("Open", stats.open_count)
            st.metric("In Progress", stats.in_progress_count)
            st.metric("Resolved", stats.resolved_count)
            st.metric("Total", stats.total_count)
        except Exception as e:
            show_error(f"Error loading stats: {str(e)}")


def render_ticket_list():
    """Render the list of all tickets."""
    st.markdown("## 📬 All Support Tickets")
    
    try:
        tickets_data = ticket_repo.get_all_tickets()
        
        if not tickets_data:
            show_info("No tickets found. Create your first ticket!")
            return
        
        # Convert to Ticket objects
        tickets = [Ticket.from_dict(t) for t in tickets_data]
        
        # Display tickets
        for ticket in tickets:
            render_ticket_card(ticket)
    
    except Exception as e:
        show_error(f"Error loading tickets: {str(e)}")
        st.exception(e)


def render_create_ticket():
    """Render the create ticket form."""
    st.markdown("## ➕ Create New Ticket")
    
    with st.form("create_ticket_form"):
        title = st.text_input(
            "Ticket Title",
            placeholder="Brief description of the issue"
        )
        
        created_by = st.text_input(
            "Your Email",
            placeholder="your.email@company.com",
            value=st.session_state.user_email
        )
        
        initial_message = st.text_area(
            "Description",
            placeholder="Detailed description of the issue...",
            height=150,
            max_chars=app_config.max_message_length
        )
        
        submitted = st.form_submit_button(
            "Create Ticket",
            use_container_width=True
        )
        
        if submitted:
            # Validate inputs
            title_valid, title_error = validate_ticket_title(title)
            if not title_valid:
                show_error(title_error)
                return
            
            if not validate_email(created_by):
                show_error("Please enter a valid email address")
                return
            
            if initial_message:
                message_valid, message_error = validate_message(
                    initial_message,
                    app_config.max_message_length
                )
                if not message_valid:
                    show_error(message_error)
                    return
            
            try:
                # Create the ticket
                ticket_id = ticket_repo.create_ticket(title, created_by)
                
                # Add initial message if provided
                if initial_message:
                    message_repo.add_message(
                        ticket_id,
                        initial_message,
                        created_by
                    )
                
                # Save user email for next time
                st.session_state.user_email = created_by
                
                show_success(f"Ticket #{ticket_id} created successfully!")
                st.session_state.selected_ticket = ticket_id
                st.session_state.view_mode = 'detail'
                st.rerun()
            
            except Exception as e:
                show_error(f"Error creating ticket: {str(e)}")
                st.exception(e)


def render_ticket_detail():
    """Render the detail view for a single ticket."""
    ticket_id = st.session_state.selected_ticket
    
    if not ticket_id:
        show_error("No ticket selected")
        st.session_state.view_mode = 'list'
        return
    
    try:
        # Get ticket details
        ticket_data = ticket_repo.get_ticket_by_id(ticket_id)
        
        if not ticket_data:
            show_error("Ticket not found")
            st.session_state.view_mode = 'list'
            return
        
        ticket = Ticket.from_dict(ticket_data)
        
        # Ticket header
        col1, col2 = st.columns([3, 1])
        
        with col1:
            st.markdown(f"## 🎫 {ticket.title}")
            st.markdown(f"**Ticket ID:** #{ticket.ticket_id}")
            st.markdown(f"**Created by:** {ticket.created_by}")
            st.markdown(f"**Created at:** {ticket.formatted_date}")
        
        with col2:
            st.markdown("### Update Status")
            new_status = st.selectbox(
                "Status",
                options=list(app_config.ticket_statuses),
                index=list(app_config.ticket_statuses).index(ticket.status),
                format_func=lambda x: x.replace('_', ' ').title()
            )
            
            if new_status != ticket.status:
                if st.button("Update Status", use_container_width=True):
                    try:
                        ticket_repo.update_ticket_status(ticket_id, new_status)
                        show_success(f"Status updated to {new_status.replace('_', ' ').title()}")
                        st.rerun()
                    except Exception as e:
                        show_error(f"Error updating status: {str(e)}")
        
        st.markdown("---")
        
        # Messages section
        st.markdown("### 💬 Conversation")
        
        messages_data = message_repo.get_messages_for_ticket(ticket_id)
        
        if messages_data:
            messages = [Message.from_dict(m) for m in messages_data]
            for message in messages:
                render_message_bubble(message)
        else:
            show_info("No messages yet. Be the first to comment!")
        
        st.markdown("---")
        
        # Add new message
        st.markdown("### ✍️ Add a Message")
        
        with st.form("add_message_form"):
            col1, col2 = st.columns([3, 1])
            
            with col1:
                new_message = st.text_area(
                    "Your message",
                    placeholder="Type your message here...",
                    height=100,
                    max_chars=app_config.max_message_length
                )
            
            with col2:
                message_author = st.text_input(
                    "Your email",
                    value=st.session_state.user_email or ticket.created_by
                )
            
            if st.form_submit_button("Send Message", use_container_width=True):
                # Validate inputs
                message_valid, message_error = validate_message(
                    new_message,
                    app_config.max_message_length
                )
                if not message_valid:
                    show_error(message_error)
                    return
                
                if not validate_email(message_author):
                    show_error("Please enter a valid email address")
                    return
                
                try:
                    message_repo.add_message(
                        ticket_id,
                        new_message,
                        message_author
                    )
                    
                    # Save user email for next time
                    st.session_state.user_email = message_author
                    
                    show_success("Message sent!")
                    st.rerun()
                
                except Exception as e:
                    show_error(f"Error sending message: {str(e)}")
    
    except Exception as e:
        show_error(f"Error loading ticket details: {str(e)}")
        st.exception(e)


def main():
    """Main application entry point."""
    # Header
    st.markdown(
        f'<div class="main-header">{app_config.page_icon} {app_config.page_title}</div>',
        unsafe_allow_html=True
    )
    
    # Render sidebar
    render_sidebar()
    
    # Render main content based on view mode
    view_mode = st.session_state.view_mode
    
    if view_mode == 'list':
        render_ticket_list()
    elif view_mode == 'create':
        render_create_ticket()
    elif view_mode == 'detail':
        render_ticket_detail()
    else:
        show_error(f"Unknown view mode: {view_mode}")
        st.session_state.view_mode = 'list'


if __name__ == "__main__":
    main()