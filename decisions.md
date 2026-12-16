# DECISIONS 
## A. How does the code choose between competing duties ?

This happens in `choose_duty()` function in `crew_planner/planner.py` . I went with exhaustive search or brute force 

1. EVery proposal goes through `evaluate_duties()` (`rules.py`), which cehcks leg count , station match , the 15 minute connection and 90 minut total limit . Illegal duties are dropped

2. I then Try every single duty and every pair of legal duties . Pairs that share a leg are skipped
  
3. Each option gets a score , `(legs covered , -crew covered , -total waiting)`. Python compares tuples left to right, so this is the same order as the rules i.e most legs first , then fewer crews and then least waiting . 


With 12 proposals that is 1 empty plan + 12 Singles + 66 pairs = 79 options at most , so there is nothing to gain from over optimzing here .

It can't miss a better plan because every allowed feasible choice (zero , one or two legal duties ) is actually scored (Only if it passes non overlapping rule). On a full tie the first one is found is kept and since duty IDs are sorted the output is the same on every run.

`test_random_small_cases_against_independent_oracle` checks this on 300 random cases against a separate scorer written inside the test. `test_longest_duty_first_loses_coverage` shows a case where picking the longest duty first would give the wrong answer.


## b. An example where one time change flips the plan
 
| Leg | Route | Depart | Arrive |
|-----|-------|--------|--------|
| L1 | A to B | 0 | 20 |
| L2 | B to C | 35 | 55 |
| L3 | B to D | 45 | 65 |
 
Duties: `P1 = [L1, L2]`, `P2 = [L1, L3]`, `P3 = [L3]`
 
**Before:** `P1 + P3`. All 3 legs covered with 2 crews, status `COMPLETE`. L1 arrives at 20 and L2 departs at 35, which is exactly 15 minutes, so P1 is legal.
 
**Change:** L1 now arrives at 25 instead of 20.
 
**After:** `P2` only. L1 and L3 are covered, L2 is uncovered, status `PARTIAL`.
 
The rule that forces this is the **15 minute minimum connection**. L1 to L2 is now only 10 minutes, so P1 is illegal. L1 to L3 is still 20 minutes, so P2 is legal (65 minutes total, under 90). P3 can't be added to P2 because both use L3. P2 covers 2 legs and P3 alone covers 1, so P2 wins.

## c. A design choice, and the alternative I set aside
 
**Chosen:** on every update, run the whole search again on the new timetable. `solve()` applies the updates one after another and calls `plan_snapshot()` for each, which runs `choose_duty()` and then `validation_errors()`.
 
**Set aside:** caching the legality of each duty and rechecking only the duties that contain the changed leg.
 
Only one leg changes at a time, so caching is possible. But the cache has to be invalidated in both directions: a legal duty can become illegal, and an illegal one can become legal again after a later update. Waiting time can also change while the duty stays legal, so that has to be refreshed too. The search over pairs would still need to run again. For at most 12 proposals this saves almost nothing and adds a place for stale data bugs.
 
**Test that would catch a mistake:** `test_cumulative_updates_and_recovery`. Duty `p = [a, b, c]` is legal at the start. The first update makes `a` arrive late and breaks it. The second changes `c` while `p` is still illegal. The third restores `a`, and `p` has to be selected again. Expected selections are `[p]`, `[q, r]`, `[q, r]`, `[p]`.
 
- If an old "legal" result is reused, `p` gets picked after the first update. The validator checks the current timetable, so it raises `RuntimeError`.
- If an old "illegal" result is reused, the last plan stays `[q, r]`. That plan is feasible, so the validator accepts it, and only the assertion in the test catches it.
 
`test_waiting_only_change_replans` covers the other case, where both duties stay legal but the one with less waiting changes.
 
One limit to be aware of: the validator reuses `evaluate_duty()`, so it would not catch a wrong rule inside that function. The boundary tests and the oracle test cover that. It also only checks that a plan is feasible and reported correctly, not that it is the best one.

