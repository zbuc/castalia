"""
Abstract base class for ticketing system integrations.

All ticketing plugins must inherit from TicketingPlugin and implement
the required methods.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum


class TicketCreationMode(Enum):
    """Mode for bulk ticket creation."""
    SINGLE_BULK = "single_bulk"  # One ticket for all findings
    INDIVIDUAL = "individual"     # One ticket per finding


@dataclass
class TicketData:
    """Data for creating a ticket."""
    finding_id: str
    package_name: str
    package_version: str
    cve_id: str
    severity: str
    resource_type: str
    resource_id: str
    file_path: Optional[str]
    source_lambda_layer_arn: Optional[str]
    inspector_score: float
    inspector_arn: str
    remediation_steps: str
    analyst_name: str


@dataclass
class TicketResult:
    """Result of ticket creation."""
    success: bool
    ticket_id: Optional[str]
    ticket_url: Optional[str]
    error: Optional[str] = None
    finding_id: Optional[str] = None


class TicketingPlugin(ABC):
    """
    Abstract base class for ticketing system integrations.

    All ticketing plugins must implement these methods to provide
    a consistent interface for ticket operations.
    """

    def __init__(self, config: Dict[str, Any], logger_callback=None):
        """
        Initialize the plugin.

        Args:
            config: Plugin-specific configuration (credentials, URLs, etc.)
            logger_callback: Optional function to call for logging (for real-time log panel)
        """
        self.config = config
        self.logger_callback = logger_callback

    def log(self, message: str, level: str = "info"):
        """
        Log a message (sent to both standard logging and real-time log panel).

        Args:
            message: The log message
            level: Log level (info, warning, error, debug)
        """
        if self.logger_callback:
            self.logger_callback(message, level)

    @abstractmethod
    def test_connection(self) -> bool:
        """
        Test the connection to the ticketing system.

        Returns:
            True if connection successful, False otherwise
        """
        pass

    @abstractmethod
    def create_ticket(self, ticket_data: TicketData) -> TicketResult:
        """
        Create a single ticket.

        Args:
            ticket_data: Data for the ticket

        Returns:
            TicketResult with ticket ID and URL
        """
        pass

    @abstractmethod
    def bulk_create_tickets(
        self,
        tickets_data: List[TicketData],
        mode: TicketCreationMode,
        bulk_title: Optional[str] = None,
        bulk_description: Optional[str] = None
    ) -> List[TicketResult]:
        """
        Create tickets in bulk.

        Args:
            tickets_data: List of ticket data
            mode: Single bulk ticket or individual tickets
            bulk_title: Title for single bulk ticket (used only in SINGLE_BULK mode)
            bulk_description: Additional description for bulk ticket

        Returns:
            List of TicketResult objects
        """
        pass

    @abstractmethod
    def get_ticket_status(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the current status of a ticket.

        Args:
            ticket_id: The ticket ID

        Returns:
            Dict with ticket status information, or None if not found
        """
        pass

    @abstractmethod
    def update_ticket(self, ticket_id: str, updates: Dict[str, Any]) -> bool:
        """
        Update an existing ticket.

        Args:
            ticket_id: The ticket ID
            updates: Fields to update

        Returns:
            True if successful, False otherwise
        """
        pass

    @abstractmethod
    def check_duplicate_ticket(self, ticket_data: TicketData) -> Optional[Dict[str, Any]]:
        """
        Check if a similar ticket already exists.

        Args:
            ticket_data: Data to check for duplicates

        Returns:
            Dict with existing ticket info if found, None otherwise
        """
        pass

    @abstractmethod
    def get_auth_url(self) -> Optional[str]:
        """
        Get the OAuth/authentication URL for the ticketing system.

        Returns:
            Authentication URL, or None if not applicable
        """
        pass

    @abstractmethod
    def handle_auth_callback(self, callback_data: Dict[str, Any]) -> bool:
        """
        Handle OAuth callback.

        Args:
            callback_data: Data from OAuth callback

        Returns:
            True if authentication successful
        """
        pass
