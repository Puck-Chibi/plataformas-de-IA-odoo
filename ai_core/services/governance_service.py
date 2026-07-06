from odoo import _


class GovernanceService:
    """Validates whether an agent is allowed to perform a given action."""

    @staticmethod
    def check_permission(agent, action):
        """Check if an agent is allowed to perform action.
        Returns: bool - True if allowed, False if denied.
        Default policy: denied unless explicitly allowed.
        """
        if not agent or not agent.exists():
            return False
        for perm in agent.permission_ids:
            if perm.action == action:
                return perm.allowed
        return False

    @staticmethod
    def get_allowed_actions(agent):
        """Return list of allowed action codes for an agent."""
        if not agent or not agent.exists():
            return []
        return [
            perm.action for perm in agent.permission_ids if perm.allowed
        ]

    @staticmethod
    def get_blocked_actions(agent):
        """Return list of blocked action codes for an agent."""
        if not agent or not agent.exists():
            return []
        return [
            perm.action for perm in agent.permission_ids if not perm.allowed
        ]

    @staticmethod
    def assert_permission(agent, action):
        """Raise a UserError if the agent is not allowed to perform the action."""
        from odoo.exceptions import UserError
        if not GovernanceService.check_permission(agent, action):
            raise UserError(
                _("Agent '%(agent)s' is not allowed to perform action: %(action)s",
                  agent=agent.name,
                  action=action)
            )
