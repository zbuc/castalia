"""
Plugin manager for ticketing system integrations.

Handles loading, configuring, and managing ticketing plugins.
"""

import os
import json
from typing import Dict, Optional, Any

from .base import TicketingPlugin
from .jira_plugin import JiraPlugin


class PluginManager:
    """
    Manages ticketing system plugins.

    Loads plugin configuration and instantiates the appropriate plugin.
    """

    # Registry of available plugins
    PLUGINS = {
        'jira': JiraPlugin,
        # Add more plugins here as they're implemented
        # 'github': GitHubPlugin,
        # 'servicenow': ServiceNowPlugin,
    }

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize plugin manager.

        Args:
            config_path: Path to plugin configuration file
        """
        self.config_path = config_path or os.path.expanduser('~/.castalia/plugins_config.json')
        self._plugins = {}
        self._load_config()

    def _load_config(self):
        """Load plugin configuration from file or environment."""
        # Try to load from file first
        if os.path.exists(self.config_path):
            with open(self.config_path, 'r') as f:
                self.config = json.load(f)
        else:
            # Fall back to environment variables
            self.config = {
                'jira': {
                    'jira_url': os.environ.get('JIRA_URL'),
                    'oauth_client_id': os.environ.get('JIRA_OAUTH_CLIENT_ID'),
                    'oauth_client_secret': os.environ.get('JIRA_OAUTH_CLIENT_SECRET'),
                    'project_key': os.environ.get('JIRA_PROJECT_KEY'),
                    'issue_type': os.environ.get('JIRA_ISSUE_TYPE', 'Task'),
                    'access_token': os.environ.get('JIRA_ACCESS_TOKEN'),
                }
            }

    def save_config(self):
        """Save current configuration to file."""
        os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
        with open(self.config_path, 'w') as f:
            json.dump(self.config, f, indent=2)

    def get_plugin(
        self,
        plugin_name: str,
        logger_callback=None
    ) -> Optional[TicketingPlugin]:
        """
        Get or create a plugin instance.

        Args:
            plugin_name: Name of the plugin (e.g., 'jira')
            logger_callback: Optional logger callback for real-time logs

        Returns:
            Plugin instance or None if not found/configured
        """
        # Return cached instance if available
        if plugin_name in self._plugins:
            return self._plugins[plugin_name]

        # Check if plugin exists
        if plugin_name not in self.PLUGINS:
            raise ValueError(f"Unknown plugin: {plugin_name}. Available: {list(self.PLUGINS.keys())}")

        # Get plugin configuration
        plugin_config = self.config.get(plugin_name, {})

        # Validate configuration
        if not self._validate_config(plugin_name, plugin_config):
            raise ValueError(f"Invalid configuration for plugin: {plugin_name}")

        # Create and cache plugin instance
        plugin_class = self.PLUGINS[plugin_name]
        plugin = plugin_class(plugin_config, logger_callback)
        self._plugins[plugin_name] = plugin

        return plugin

    def _validate_config(self, plugin_name: str, config: Dict[str, Any]) -> bool:
        """
        Validate plugin configuration.

        Args:
            plugin_name: Name of the plugin
            config: Plugin configuration

        Returns:
            True if valid, False otherwise
        """
        if plugin_name == 'jira':
            required = ['jira_url', 'project_key']
            # OAuth or access token required
            has_oauth = 'oauth_client_id' in config and 'oauth_client_secret' in config
            has_token = 'access_token' in config

            return all(k in config and config[k] for k in required) and (has_oauth or has_token)

        return False

    def list_plugins(self) -> Dict[str, bool]:
        """
        List all available plugins and their configuration status.

        Returns:
            Dict mapping plugin name to configured status
        """
        status = {}
        for plugin_name in self.PLUGINS:
            plugin_config = self.config.get(plugin_name, {})
            status[plugin_name] = self._validate_config(plugin_name, plugin_config)

        return status

    def update_plugin_config(self, plugin_name: str, updates: Dict[str, Any]):
        """
        Update plugin configuration.

        Args:
            plugin_name: Name of the plugin
            updates: Configuration updates
        """
        if plugin_name not in self.config:
            self.config[plugin_name] = {}

        self.config[plugin_name].update(updates)

        # Clear cached instance to force reload with new config
        if plugin_name in self._plugins:
            del self._plugins[plugin_name]

        # Save to file
        self.save_config()

    def test_plugin(self, plugin_name: str) -> bool:
        """
        Test plugin connection.

        Args:
            plugin_name: Name of the plugin to test

        Returns:
            True if connection successful
        """
        try:
            plugin = self.get_plugin(plugin_name)
            return plugin.test_connection()
        except Exception as e:
            print(f"Plugin test failed: {e}")
            return False
