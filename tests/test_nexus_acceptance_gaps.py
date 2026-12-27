"""Permanent focused tests for the read-only P3.5 checklist."""
from copy import deepcopy
import unittest

from aurex.nexus_acceptance_gaps import acceptance_gaps


CASES = [['all_passed', [['interfaces', 'docs'], ['docs', 'interfaces'], []], []],
 ['missing', [['interfaces', 'docs'], ['docs'], []], ['interfaces']],
 ['failed_overrides', [['interfaces', 'docs'], ['interfaces', 'docs'], ['docs']], ['docs']],
 ['ordered_unique', [['z', 'a', 'z', 'q'], [], []], ['z', 'a', 'q']],
 ['ignore_malformed', [[None, '', [], {}, 'a', 'b'], [{}, True, 'a'], [[]]], ['b']],
 ['bad_pass_list', [['a'], 'a', []], ['a']],
 ['bad_failure_list', [['a', 'b'], ['a', 'b'], None], ['a', 'b']],
 ['bad_requirements', [{}, [], []], []]]


class AcceptanceGapTests(unittest.TestCase):
    def test_contract_cases_and_inputs_unchanged(self):
        for name, args, want in CASES:
            with self.subTest(case=name):
                before = deepcopy(args)
                self.assertEqual(acceptance_gaps(*args), want)
                self.assertEqual(args, before)

    def test_results_are_independent(self):
        requirements = ["interface", "rollback"]
        first = acceptance_gaps(requirements, ["rollback"], [])
        first.append("unrelated")
        self.assertEqual(acceptance_gaps(requirements, ["rollback"], []), ["interface"])

    def test_unreadable_failure_list_keeps_every_check_open(self):
        self.assertEqual(acceptance_gaps(["schema", "rollback", "schema"], ["schema", "rollback"], {}),
                         ["schema", "rollback"])
