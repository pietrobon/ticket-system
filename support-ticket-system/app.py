"""Support Ticket System - Main Application.

A Databricks App for managing support tickets backed by Lakebase Postgres.
"""

import logging

import streamlit as st

from config import ConfigError, app_config
from database import (
    get_message_repository,
    get_ticket_repository,
    invalidate_reads,
    load_messages,
    load_priority_counts,
    load_status_counts,
    load_ticket,
    load_tickets,
)
from models import Message, Ticket, TicketPriority, TicketStats, TicketStatus
from utils import (
    display_name,
    get_current_user,
    init_session_state,
    relative_time,
    render_empty_state,
    render_message,
    render_priority_badge,
    render_status_badge,
    render_ticket_card,
    report_error,
    show_error,
    show_errors,
    show_info,
    show_success,
    validate_email,
    validate_message,
    validate_ticket_title,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

st.set_page_config(
    page_title=app_config.page_title,
    page_icon=app_config.page_icon,
    layout=app_config.layout,
    initial_sidebar_state=app_config.initial_sidebar_state,
)

init_session_state()

STATUS_LABELS = {
    "All": "All",
    **{status: TicketStatus.from_string(status).display_name()
       for status in app_config.ticket_statuses},
}


def author_email() -> str:
    """Get the email to attribute an action to.

    Returns:
        The authenticated user's email, or whatever was entered locally
    """
    return get_current_user() or st.session_state.user_email


def go_to(view: str, ticket_id: int = None) -> None:
    """Switch the main view.

    Args:
        view: One of 'list' or 'detail'
        ticket_id: Ticket to show when the view is 'detail'
    """
    st.session_state.view_mode = view
    st.session_state.selected_ticket = ticket_id


@st.dialog("New ticket", width="large")
def new_ticket_dialog() -> None:
    """Collect and create a new ticket in a modal."""
    identity = get_current_user()

    title = st.text_input(
        "Title",
        placeholder="Brief description of the issue",
        help="Between 5 and 255 characters — this is what shows in the list.",
    )
    description = st.text_area(
        "Description",
        placeholder="What happened? What did you expect?",
        height=160,
        max_chars=app_config.max_message_length,
        help="Optional, but the more detail the faster this gets resolved.",
    )

    priority_col, category_col = st.columns(2)
    with priority_col:
        priority = st.selectbox(
            "Priority",
            options=list(app_config.ticket_priorities),
            index=list(app_config.ticket_priorities).index('medium'),
            format_func=lambda value: TicketPriority.from_string(value).display_name(),
        )
    with category_col:
        category = st.selectbox(
            "Category",
            options=list(app_config.ticket_categories),
            index=list(app_config.ticket_categories).index('other'),
            format_func=str.title,
        )

    if identity:
        st.caption(f"Filed as {identity}")
        created_by = identity
    else:
        created_by = st.text_input(
            "Your email",
            value=st.session_state.user_email,
            placeholder="your.email@company.com",
        )

    if st.button("Create ticket", type="primary", icon=":material/send:"):
        errors = []

        title_valid, title_error = validate_ticket_title(title)
        if not title_valid:
            errors.append(title_error)

        if not validate_email(created_by):
            errors.append(
                "That email address does not look right — use the form "
                "`name@company.com`."
            )

        if description:
            message_valid, message_error = validate_message(
                description, app_config.max_message_length
            )
            if not message_valid:
                errors.append(message_error)

        if errors:
            show_errors(errors)
            return

        try:
            ticket_id = get_ticket_repository().create_ticket(
                title.strip(), created_by, priority, category
            )

            if description:
                get_message_repository().add_message(
                    ticket_id, description.strip(), created_by
                )

            invalidate_reads()
            st.session_state.user_email = created_by
            go_to('detail', ticket_id)
            st.rerun()
        except Exception as e:
            report_error("Could not create the ticket", e)


def render_sidebar() -> None:
    """Render the sidebar with navigation and stats."""
    with st.sidebar:
        st.markdown(f"## {app_config.page_icon} {app_config.page_title}")

        if st.button(
            "New ticket",
            type="primary",
            icon=":material/add:",
            width="stretch",
        ):
            new_ticket_dialog()

        if st.button(
            "All tickets",
            icon=":material/inbox:",
            width="stretch",
        ):
            go_to('list')
            st.rerun()

        st.divider()

        try:
            stats = TicketStats.from_status_dict(load_status_counts())

            left, right = st.columns(2)
            with left:
                st.metric("Open", stats.open_count, border=True)
                st.metric("Resolved", stats.resolved_count, border=True)
            with right:
                st.metric("In progress", stats.in_progress_count, border=True)
                st.metric("Total", stats.total_count, border=True)

            # Listed in severity order — a bar chart sorts the labels
            # alphabetically, which reads as noise for an ordered scale.
            priority_counts = load_priority_counts()
            st.caption("Unresolved by priority")
            for priority in reversed(app_config.ticket_priorities):
                badge, count = st.columns([3, 1], vertical_alignment="center")
                with badge:
                    render_priority_badge(priority)
                with count:
                    st.markdown(f"**{priority_counts.get(priority, 0)}**")
        except Exception as e:
            report_error("Could not load ticket stats", e)

        st.divider()

        identity = get_current_user()
        if identity:
            st.caption(f":material/account_circle: {display_name(identity)}")


def render_ticket_list() -> None:
    """Render the filterable list of tickets."""
    try:
        tickets = [Ticket.from_dict(t) for t in load_tickets()]
    except Exception as e:
        report_error("Could not load tickets", e)
        return

    notice = st.session_state.pop('deleted_notice', None)
    if notice:
        show_success(notice)

    st.subheader("Tickets")

    # Every filter is bound to session state through `key`. Passing `index=`,
    # `default=` or `value=` back in from session state would change the
    # widget's identity on the rerun that follows a change, and Streamlit
    # would discard that change — the widget would only stick on a second
    # click. init_session_state() seeds the starting values.
    status_col, search_col = st.columns([3, 2], vertical_alignment="center")
    with status_col:
        st.segmented_control(
            "Status",
            options=list(STATUS_LABELS),
            format_func=lambda value: STATUS_LABELS[value],
            key="status_filter",
            label_visibility="collapsed",
        )
    with search_col:
        st.text_input(
            "Search",
            placeholder="Search tickets",
            icon=":material/search:",
            key="search",
            label_visibility="collapsed",
        )

    priority_col, category_col = st.columns(2)
    with priority_col:
        st.selectbox(
            "Priority",
            options=["All", *app_config.ticket_priorities],
            format_func=lambda value: (
                "Any priority" if value == "All"
                else TicketPriority.from_string(value).display_name()
            ),
            key="priority_filter",
            label_visibility="collapsed",
        )
    with category_col:
        st.selectbox(
            "Category",
            options=["All", *app_config.ticket_categories],
            format_func=lambda value: (
                "Any category" if value == "All" else value.title()
            ),
            key="category_filter",
            label_visibility="collapsed",
        )

    # Deselecting a segmented control yields None, which means "no filter".
    status_filter = st.session_state.status_filter or "All"
    priority_filter = st.session_state.priority_filter or "All"
    category_filter = st.session_state.category_filter or "All"
    search = (st.session_state.search or "").strip().lower()

    visible = [
        ticket for ticket in tickets
        if (status_filter == "All" or ticket.status == status_filter)
        and (priority_filter == "All" or ticket.priority == priority_filter)
        and (category_filter == "All" or ticket.category == category_filter)
        and (
            not search
            or search in ticket.title.lower()
            or search in ticket.created_by.lower()
        )
    ]

    if not tickets:
        render_empty_state(
            ":material/inbox:",
            "No tickets yet",
            "Use “New ticket” in the sidebar to file the first one.",
        )
        return

    if not visible:
        render_empty_state(
            ":material/search_off:",
            "Nothing matches these filters",
            "Try a different status or clear the search box.",
        )
        return

    st.caption(f"{len(visible)} of {len(tickets)} tickets")

    for ticket in visible:
        if render_ticket_card(ticket):
            go_to('detail', ticket.ticket_id)
            st.rerun()


def update_status(ticket_id: int, widget_key: str) -> None:
    """Persist a status change made from the detail view.

    Args:
        ticket_id: Ticket being updated
        widget_key: Session-state key of the status control
    """
    new_status = st.session_state.get(widget_key)
    if not new_status:
        return

    try:
        get_ticket_repository().update_ticket_status(ticket_id, new_status)
        invalidate_reads()
    except Exception as e:
        report_error("Could not update the status", e)


def update_priority(ticket_id: int, widget_key: str) -> None:
    """Persist a priority change made from the detail view.

    Args:
        ticket_id: Ticket being updated
        widget_key: Session-state key of the priority control
    """
    new_priority = st.session_state.get(widget_key)
    if not new_priority:
        return

    try:
        get_ticket_repository().update_ticket_priority(ticket_id, new_priority)
        invalidate_reads()
    except Exception as e:
        report_error("Could not update the priority", e)


@st.dialog("Delete ticket")
def confirm_delete_dialog(ticket: Ticket, message_count: int) -> None:
    """Ask for confirmation before deleting a ticket.

    Args:
        ticket: The ticket about to be deleted
        message_count: How many messages will go with it
    """
    st.markdown(f"**#{ticket.ticket_id} · {ticket.title}**")
    st.warning(
        f"This permanently deletes the ticket and its {message_count} "
        f"message{'s' if message_count != 1 else ''}. It cannot be undone.",
        icon=":material/warning:",
    )

    cancel, delete = st.columns(2)
    with cancel:
        if st.button("Cancel", width="stretch"):
            st.rerun()
    with delete:
        if st.button(
            "Delete permanently",
            type="primary",
            icon=":material/delete_forever:",
            width="stretch",
        ):
            try:
                get_ticket_repository().delete_ticket(ticket.ticket_id)
                invalidate_reads()
                st.session_state.deleted_notice = (
                    f"Ticket #{ticket.ticket_id} was deleted."
                )
                go_to('list')
                st.rerun()
            except Exception as e:
                report_error("Could not delete the ticket", e)


def render_ticket_detail() -> None:
    """Render the detail view for a single ticket."""
    ticket_id = st.session_state.selected_ticket

    if not ticket_id:
        go_to('list')
        st.rerun()

    try:
        ticket_data = load_ticket(ticket_id)
    except Exception as e:
        report_error("Could not load the ticket", e)
        return

    if not ticket_data:
        show_error("That ticket no longer exists")
        go_to('list')
        return

    ticket = Ticket.from_dict(ticket_data)

    back, delete = st.columns([3, 1], vertical_alignment="center")
    with back:
        if st.button("Back to tickets", icon=":material/arrow_back:", type="tertiary"):
            go_to('list')
            st.rerun()
    with delete:
        if st.button(
            "Delete",
            icon=":material/delete:",
            type="tertiary",
            width="stretch",
        ):
            confirm_delete_dialog(ticket, len(load_messages(ticket_id)))

    with st.container(border=True):
        heading, badges = st.columns([4, 1.4], vertical_alignment="center")
        with heading:
            st.markdown(f"### {ticket.title}")
            st.caption(
                f"#{ticket.ticket_id} · {ticket.category.title()} · opened by "
                f"{display_name(ticket.created_by)} · "
                f"{relative_time(ticket.created_at)} · updated "
                f"{relative_time(ticket.updated_at)}"
            )
        with badges:
            render_status_badge(ticket.status)
            render_priority_badge(ticket.priority)

        status_col, priority_col = st.columns(2)

        with status_col:
            status_key = f"status_{ticket.ticket_id}"
            st.segmented_control(
                "Status",
                options=list(app_config.ticket_statuses),
                format_func=lambda value: TicketStatus.from_string(value).display_name(),
                default=ticket.status,
                key=status_key,
                on_change=update_status,
                args=(ticket.ticket_id, status_key),
            )

        with priority_col:
            priority_key = f"priority_{ticket.ticket_id}"
            st.selectbox(
                "Priority",
                options=list(app_config.ticket_priorities),
                index=list(app_config.ticket_priorities).index(ticket.priority),
                format_func=lambda value: TicketPriority.from_string(
                    value
                ).display_name(),
                key=priority_key,
                on_change=update_priority,
                args=(ticket.ticket_id, priority_key),
            )

    try:
        messages = [Message.from_dict(m) for m in load_messages(ticket_id)]
    except Exception as e:
        report_error("Could not load the conversation", e)
        return

    if messages:
        for message in messages:
            render_message(message, ticket.created_by)
    else:
        show_info("No messages yet — start the conversation below.")

    reply = st.chat_input("Write a reply…", max_chars=app_config.max_message_length)
    if reply:
        author = author_email()
        message_valid, message_error = validate_message(
            reply, app_config.max_message_length
        )
        if not message_valid:
            show_error(message_error)
            return
        if not validate_email(author):
            show_error("Set a valid email address before replying")
            return

        try:
            get_message_repository().add_message(ticket_id, reply, author)
            invalidate_reads()
            st.session_state.user_email = author
            st.rerun()
        except Exception as e:
            report_error("Could not send the message", e)


def main() -> None:
    """Main application entry point."""
    try:
        get_ticket_repository()
    except ConfigError as e:
        show_error(str(e))
        st.stop()
    except Exception as e:
        report_error("Could not connect to the database", e)
        st.stop()

    render_sidebar()

    if st.session_state.view_mode == 'detail':
        render_ticket_detail()
    else:
        render_ticket_list()


if __name__ == "__main__":
    main()
