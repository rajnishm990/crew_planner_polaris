import copy
import json
import random
import subprocess
import sys
import unittest
from dataclasses import replace
from itertools import product
from pathlib import Path
from unittest.mock import patch

from crew_planner import solve, validate_plan, validation_errors
from crew_planner.models import Leg
from crew_planner.planner import plan_snapshot
from crew_planner.rules import evaluate_duty

ROOT = Path(__file__).resolve().parents[1]


def leg(id, depart, arrive, origin='A', destination='A'):
    return dict(id=id, origin=origin, destination=destination, depart=depart, arrive=arrive)


def input_data(legs, proposals, updates=None):
    return dict(legs=legs, proposals=proposals, updates=updates or [])


def timetable(rows):
    return {row['id']: Leg(**row) for row in rows}


def sample():
    return json.loads((ROOT / 'examples/input.json').read_text(encoding='utf-8'))


class DutyTests(unittest.TestCase):
    def test_exact_boundaries(self):
        legs = timetable([leg('a', 0, 20), leg('b', 35, 90)])
        duty = evaluate_duty('p', ['a', 'b'], legs)
        self.assertEqual((duty.duration, duty.waiting), (90, 15))
        self.assertIsNotNone(evaluate_duty('p', ['b'], legs))

    def test_one_minute_below_connection(self):
        legs = timetable([leg('a', 0, 20), leg('b', 34, 90)])
        self.assertIsNone(evaluate_duty('p', ['a', 'b'], legs))

    def test_one_minute_over_duration(self):
        legs = timetable([leg('a', 0, 20), leg('b', 35, 91)])
        self.assertIsNone(evaluate_duty('p', ['a', 'b'], legs))

    def test_single_leg_duration(self):
        legs = timetable([leg('a', 0, 90), leg('b', 0, 91)])
        self.assertIsNotNone(evaluate_duty('p', ['a'], legs))
        self.assertIsNone(evaluate_duty('q', ['b'], legs))

    def test_station_mismatch(self):
        legs = timetable([leg('a', 0, 20, 'A', 'B'), leg('b', 35, 50, 'C', 'D')])
        self.assertIsNone(evaluate_duty('p', ['a', 'b'], legs))

    def test_order_is_not_rearranged(self):
        legs = timetable([leg('b', 35, 50), leg('a', 0, 20)])
        self.assertIsNotNone(evaluate_duty('p', ['a', 'b'], legs))
        self.assertIsNone(evaluate_duty('p', ['b', 'a'], legs))

    def test_invalid_duty_structure(self):
        legs = timetable([leg('a', 0, 10)])
        for ids in ([], ['a', 'a'], ['missing'], ['a'] * 4):
            with self.subTest(ids=ids):
                self.assertIsNone(evaluate_duty('p', ids, legs))


class PlannerTests(unittest.TestCase):
    def test_supplied_example(self):
        self.assertEqual(solve(sample()), {'plans': [
            dict(snapshot='base', selected=['P1', 'P4'], uncovered=[], status='COMPLETE'),
            dict(snapshot='delay-L3', selected=['P2', 'P4'], uncovered=['L3'], status='PARTIAL'),
        ]})

    def test_longest_duty_first_loses_coverage(self):
        rows = [leg(str(i), 20*i, 20*i+5) for i in range(5)]
        proposals = {'long': ['0', '1', '2'], 'left': ['0', '3'], 'right': ['1', '4']}
        plan = solve(input_data(rows, proposals))['plans'][0]
        self.assertEqual(plan['selected'], ['left', 'right'])
        self.assertEqual(plan['uncovered'], ['2'])

    def test_fewer_crews_precedes_waiting(self):
        rows = [leg('a', 0, 10), leg('b', 40, 50)]
        plan = solve(input_data(rows, {'pair': ['a', 'b'], 'a': ['a'], 'b': ['b']}))['plans'][0]
        self.assertEqual(plan['selected'], ['pair'])

    def test_waiting_breaks_equal_coverage_and_crews(self):
        rows = [leg('a', 0, 10), leg('b', 25, 30), leg('c', 40, 50)]
        plan = solve(input_data(rows, {'z': ['a', 'b'], 'a': ['a', 'c']}))['plans'][0]
        self.assertEqual(plan['selected'], ['z'])

    def test_coverage_precedes_crews(self):
        rows = [leg('a', 0, 10), leg('b', 0, 10)]
        self.assertEqual(solve(input_data(rows, {'a': ['a'], 'b': ['b']}))['plans'][0]['selected'], ['a', 'b'])

    def test_two_crew_limit(self):
        rows = [leg(str(i), 0, 10) for i in range(3)]
        plan = solve(input_data(rows, {str(i): [str(i)] for i in range(3)}))['plans'][0]
        self.assertEqual(len(plan['selected']), 2)
        self.assertEqual(len(plan['uncovered']), 1)

    def test_empty_timetable(self):
        self.assertEqual(solve(input_data([], {}))['plans'][0],
                         dict(snapshot='base', selected=[], uncovered=[], status='COMPLETE'))

    def test_empty_proposals(self):
        plan = solve(input_data([leg('a', 0, 10)], {}))['plans'][0]
        self.assertEqual((plan['selected'], plan['uncovered'], plan['status']), ([], ['a'], 'PARTIAL'))

    def test_all_duties_illegal(self):
        plan = solve(input_data([leg('a', 0, 91)], {'p': ['a']}))['plans'][0]
        self.assertEqual(plan['selected'], [])

    def test_cumulative_updates_and_recovery(self):
        data = input_data([leg('a', 0, 10), leg('b', 30, 40), leg('c', 60, 70)],
                          {'p': ['a', 'b', 'c'], 'q': ['a'], 'r': ['c']}, [
                              dict(name='first', leg='a', depart=0, arrive=20),
                              dict(name='second', leg='c', depart=55, arrive=65),
                              dict(name='recover', leg='a', depart=0, arrive=10),
                          ])
        plans = solve(data)['plans']
        self.assertEqual([p['selected'] for p in plans], [['p'], ['q', 'r'], ['q', 'r'], ['p']])
        self.assertEqual([p['snapshot'] for p in plans], ['base', 'first', 'second', 'recover'])

    def test_input_not_mutated(self):
        data = sample()
        original = copy.deepcopy(data)
        self.assertEqual(solve(data), solve(data))
        self.assertEqual(data, original)

    def test_every_snapshot_validated_and_failure_not_silenced(self):
        with patch('crew_planner.planner.validation_errors', wraps=validation_errors) as check:
            solve(sample())
            self.assertEqual(check.call_count, 2)
        with patch('crew_planner.planner.validation_errors', return_value=['bad plan']):
            with self.assertRaisesRegex(RuntimeError, 'bad plan'):
                solve(sample())

    def test_tie_deterministic_under_input_reordering(self):
        data = sample()
        expected = solve(data)
        data['legs'].reverse()
        data['proposals'] = dict(reversed(list(data['proposals'].items())))
        self.assertEqual(solve(data), expected)

    def test_waiting_only_change_replans(self):
        rows = [leg('a', 0, 10), leg('b', 25, 30), leg('c', 35, 40)]
        plans = solve(input_data(rows, {'p': ['a', 'b'], 'q': ['a', 'c']}, [
            dict(name='move', leg='b', depart=40, arrive=45)
        ]))['plans']
        self.assertEqual([p['selected'] for p in plans], [['p'], ['q']])


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.data = sample()
        self.legs = timetable(self.data['legs'])
        self.proposals = self.data['proposals']
        self.plan = solve(self.data)['plans'][0]

    def valid(self, **changes):
        return validate_plan(dict(self.plan, **changes), 'base', self.legs, self.proposals)

    def test_accepts_optimal_and_suboptimal(self):
        self.assertTrue(self.valid())
        self.assertTrue(self.valid(selected=[], uncovered=list(self.legs), status='PARTIAL'))

    def test_rejects_wrong_snapshot(self):
        self.assertFalse(self.valid(snapshot='delay-L3'))

    def test_rejects_unknown_duty(self):
        self.assertFalse(self.valid(selected=['unknown']))

    def test_rejects_crew_limit(self):
        legs = timetable([leg(str(i), 0, 10) for i in range(3)])
        proposals = {str(i): [str(i)] for i in range(3)}
        plan = dict(snapshot='base', selected=['0', '1', '2'], uncovered=[], status='COMPLETE')
        self.assertIn('Crew limit exceeded', validation_errors(plan, 'base', legs, proposals))

    def test_rejects_overlap(self):
        self.assertFalse(self.valid(selected=['P1', 'P2'], uncovered=['L4', 'L5'], status='PARTIAL'))

    def test_rejects_duplicate_duty(self):
        self.assertFalse(self.valid(selected=['P1', 'P1'], uncovered=['L4', 'L5'], status='PARTIAL'))

    def test_rejects_previous_plan_after_update(self):
        self.legs['L3'] = replace(self.legs['L3'], arrive=95)
        stale = dict(self.plan, snapshot='delay-L3')
        self.assertIn('Illegal duty: P1', validation_errors(stale, 'delay-L3', self.legs, self.proposals))
        self.assertTrue(validate_plan(solve(self.data)['plans'][1], 'delay-L3', self.legs, self.proposals))

    def test_rejects_bad_uncovered(self):
        for uncovered in (['L1'], ['missing'], ['L1', 'L1']):
            self.assertFalse(self.valid(uncovered=uncovered))
        self.assertFalse(self.valid(selected=['P1'], uncovered=['L4', 'L4', 'L5'], status='PARTIAL'))

    def test_rejects_missing_uncovered(self):
        self.assertFalse(self.valid(selected=['P1'], uncovered=['L4'], status='PARTIAL'))

    def test_rejects_bad_status(self):
        self.assertFalse(self.valid(status='PARTIAL'))
        self.assertFalse(self.valid(selected=['P1'], uncovered=['L4', 'L5'], status='COMPLETE'))

    def test_rejects_malformed_plan(self):
        for plan in (None, [], {}, dict(self.plan, selected='P1'), dict(self.plan, uncovered=[{}])):
            self.assertFalse(validate_plan(plan, 'base', self.legs, self.proposals))

    def test_order_is_irrelevant(self):
        self.assertTrue(self.valid(selected=['P4', 'P1']))
        self.assertTrue(self.valid(selected=['P1'], uncovered=['L5', 'L4'], status='PARTIAL'))


class OracleTests(unittest.TestCase):
    def test_random_small_cases_against_independent_oracle(self):
        rng = random.Random(42)
        for trial in range(300):
            rows = [leg(str(i), i*20, i*20+rng.randint(1, 12),
                        rng.choice('AB'), rng.choice('AB')) for i in range(rng.randint(0, 10))]
            ids = [row['id'] for row in rows]
            proposals = {str(i): rng.sample(ids, rng.randint(1, min(3, len(ids))))
                         for i in range(rng.randint(0, 12))} if ids else {}
            if ids:
                for i in range(min(3, len(ids))):
                    proposals[str(i)] = [ids[i]]
            legs = timetable(rows)
            plan = plan_snapshot('base', legs, proposals)
            lookup = {row['id']: row for row in rows}

            def score(selected):
                used, waiting = [], 0
                for p in selected:
                    seq = [lookup[i] for i in proposals[p]]
                    if seq[-1]['arrive'] - seq[0]['depart'] > 90:
                        return None
                    for a, b in zip(seq, seq[1:]):
                        gap = b['depart'] - a['arrive']
                        if gap < 15 or a['destination'] != b['origin']:
                            return None
                        waiting += gap
                    used.extend(proposals[p])
                if len(used) != len(set(used)):
                    return None
                return len(used), -len(selected), -waiting

            options = [None, *proposals]
            scores = [score([p for p in pair if p is not None]) for pair in product(options, repeat=2)]
            with self.subTest(trial=trial):
                self.assertEqual(score(plan['selected']), max(s for s in scores if s is not None))
                self.assertTrue(validate_plan(plan, 'base', legs, proposals))

    def test_cli(self):
        result = subprocess.run([sys.executable, '-m', 'crew_planner', 'examples/input.json'],
                                cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), solve(sample()))
        self.assertEqual(result.stderr, '')


if __name__ == '__main__':
    unittest.main()
