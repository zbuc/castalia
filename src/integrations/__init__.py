"""
Ticketing system integrations for Castalia.

Provides a plugin architecture for creating tickets in various
ticketing systems (Jira, GitHub Issues, ServiceNow, etc.).
"""

from .base import TicketingPlugin, TicketData, TicketResult, TicketCreationMode
from .jira_plugin import JiraPlugin
from .plugin_manager import PluginManager

__all__ = [
    'TicketingPlugin',
    'TicketData',
    'TicketResult',
    'TicketCreationMode',
    'JiraPlugin',
    'PluginManager',
]
