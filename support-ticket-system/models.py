"""Data models for the Support Ticket System.

This module defines data classes and models that represent
tickets and messages in the application.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List
from enum import Enum


class TicketStatus(Enum):
    """Enumeration of possible ticket statuses."""
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    
    @classmethod
    def from_string(cls, status: str) -> 'TicketStatus':
        """Convert string to TicketStatus enum.
        
        Args:
            status: Status string
        
        Returns:
            TicketStatus enum value
        """
        for s in cls:
            if s.value == status:
                return s
        raise ValueError(f"Invalid status: {status}")
    
    def display_name(self) -> str:
        """Get display-friendly name for the status.
        
        Returns:
            Formatted status name
        """
        return self.value.replace('_', ' ').title()
    
    def badge_color(self) -> str:
        """Get the Streamlit badge color for this status.

        Returns:
            A color name accepted by st.badge
        """
        colors = {
            TicketStatus.OPEN: "blue",
            TicketStatus.IN_PROGRESS: "orange",
            TicketStatus.RESOLVED: "green",
        }
        return colors.get(self, "gray")

    def icon(self) -> str:
        """Get the Material icon for this status.

        Returns:
            A Streamlit Material icon token
        """
        icons = {
            TicketStatus.OPEN: ":material/radio_button_unchecked:",
            TicketStatus.IN_PROGRESS: ":material/pending:",
            TicketStatus.RESOLVED: ":material/check_circle:",
        }
        return icons.get(self, ":material/help:")


class TicketPriority(Enum):
    """How urgent a ticket is."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"

    @classmethod
    def from_string(cls, priority: str) -> 'TicketPriority':
        """Convert a string to a TicketPriority.

        Args:
            priority: Priority string

        Returns:
            TicketPriority enum value

        Raises:
            ValueError: If the string is not a known priority
        """
        for p in cls:
            if p.value == priority:
                return p
        raise ValueError(f"Invalid priority: {priority}")

    def display_name(self) -> str:
        """Get display-friendly name for the priority.

        Returns:
            Formatted priority name
        """
        return self.value.title()

    def badge_color(self) -> str:
        """Get the Streamlit badge color for this priority.

        Returns:
            A color name accepted by st.badge
        """
        colors = {
            TicketPriority.LOW: "gray",
            TicketPriority.MEDIUM: "blue",
            TicketPriority.HIGH: "orange",
            TicketPriority.URGENT: "red",
        }
        return colors.get(self, "gray")

    def icon(self) -> str:
        """Get the Material icon for this priority.

        Returns:
            A Streamlit Material icon token
        """
        icons = {
            TicketPriority.LOW: ":material/arrow_downward:",
            TicketPriority.MEDIUM: ":material/remove:",
            TicketPriority.HIGH: ":material/arrow_upward:",
            TicketPriority.URGENT: ":material/priority_high:",
        }
        return icons.get(self, ":material/remove:")


@dataclass
class Ticket:
    """Represents a support ticket."""

    ticket_id: int
    title: str
    status: str
    created_by: str
    created_at: datetime
    priority: str = "medium"
    category: str = "other"
    updated_at: Optional[datetime] = None

    @property
    def status_enum(self) -> TicketStatus:
        """Get the status as an enum.
        
        Returns:
            TicketStatus enum value
        """
        return TicketStatus.from_string(self.status)
    
    @property
    def formatted_date(self) -> str:
        """Get formatted creation date.
        
        Returns:
            Formatted date string
        """
        return self.created_at.strftime('%Y-%m-%d %H:%M')
    
    def is_open(self) -> bool:
        """Check if ticket is open.
        
        Returns:
            True if ticket is open
        """
        return self.status == TicketStatus.OPEN.value
    
    def is_resolved(self) -> bool:
        """Check if ticket is resolved.
        
        Returns:
            True if ticket is resolved
        """
        return self.status == TicketStatus.RESOLVED.value
    
    @classmethod
    def from_dict(cls, data: dict) -> 'Ticket':
        """Create a Ticket instance from a dictionary.
        
        Args:
            data: Dictionary containing ticket data
        
        Returns:
            Ticket instance
        """
        return cls(
            ticket_id=data['ticket_id'],
            title=data['title'],
            status=data['status'],
            created_by=data['created_by'],
            created_at=data['created_at'],
            priority=data.get('priority') or 'medium',
            category=data.get('category') or 'other',
            updated_at=data.get('updated_at') or data['created_at'],
        )


@dataclass
class Message:
    """Represents a message in a ticket."""
    
    message_id: int
    ticket_id: int
    message_text: str
    author: str
    created_at: datetime
    
    @property
    def formatted_timestamp(self) -> str:
        """Get formatted timestamp.
        
        Returns:
            Formatted timestamp string
        """
        return self.created_at.strftime('%Y-%m-%d %H:%M:%S')
    
    @property
    def short_timestamp(self) -> str:
        """Get short formatted timestamp.
        
        Returns:
            Short formatted timestamp
        """
        return self.created_at.strftime('%H:%M')
    
    def is_from_support(self) -> bool:
        """Check if message is from support team.
        
        Returns:
            True if from support
        """
        return 'support@' in self.author.lower()
    
    @classmethod
    def from_dict(cls, data: dict) -> 'Message':
        """Create a Message instance from a dictionary.
        
        Args:
            data: Dictionary containing message data
        
        Returns:
            Message instance
        """
        return cls(
            message_id=data['message_id'],
            ticket_id=data['ticket_id'],
            message_text=data['message_text'],
            author=data['author'],
            created_at=data['created_at']
        )


@dataclass
class TicketStats:
    """Statistics about tickets."""
    
    open_count: int = 0
    in_progress_count: int = 0
    resolved_count: int = 0
    total_count: int = 0
    
    @classmethod
    def from_status_dict(cls, status_counts: dict) -> 'TicketStats':
        """Create TicketStats from a status count dictionary.
        
        Args:
            status_counts: Dictionary mapping status to count
        
        Returns:
            TicketStats instance
        """
        open_count = status_counts.get('open', 0)
        in_progress_count = status_counts.get('in_progress', 0)
        resolved_count = status_counts.get('resolved', 0)
        
        return cls(
            open_count=open_count,
            in_progress_count=in_progress_count,
            resolved_count=resolved_count,
            total_count=open_count + in_progress_count + resolved_count
        )