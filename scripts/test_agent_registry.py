import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("agent_registry", Path(__file__).with_name("agent_registry.py"))
registry = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(registry)


class AgentRegistryTests(unittest.TestCase):
    def test_catalogue_exposes_distinct_specialist_roles(self):
        roles = registry.list_roles(enabled_only=True)
        for name in ("repository_mapper", "bug_hunter", "test_analyst", "security_auditor",
                     "performance_analyst", "dependency_researcher", "architecture_reviewer",
                     "independent_critic", "documentation_auditor", "implementation_proposer"):
            self.assertIn(name, roles)

    def test_role_result_is_defensive_copy(self):
        role = registry.get_role("bug_hunter")
        role["capabilities"].append("merge_release")
        self.assertNotIn("merge_release", registry.get_role("bug_hunter")["capabilities"])

    def test_rejects_undeclared_action(self):
        with self.assertRaises(PermissionError):
            registry.validate_action("bug_hunter", "branch_write")

    def test_future_branch_writer_is_disabled(self):
        with self.assertRaises(PermissionError):
            registry.validate_action("branch_implementation_agent", "branch_write")

    def test_merge_and_secrets_are_never_agent_actions(self):
        for action in ("merge_release", "secrets_admin"):
            with self.subTest(action=action), self.assertRaises(PermissionError):
                registry.validate_action("implementation_proposer", action)

    def test_unknown_roles_and_actions_fail_closed(self):
        with self.assertRaises(KeyError):
            registry.validate_action("invented_agent", "repository_read")
        with self.assertRaises(ValueError):
            registry.validate_action("bug_hunter", "shell")


if __name__ == "__main__":
    unittest.main()
