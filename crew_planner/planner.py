from dataclasses import replace 
from itertools import combinations 

from .models import Leg , Plan , Porposals, TimeTable 
from .rules import MAX_CREWS, Duty , evaluate_duty 
from .validator import validation_errors 


def choose_duty(legs: TimeTable, proposals: Porposals) -> tuple[Duty, ...]:
    legal = []
    for duty_id in sorted(proposals):
        duty = evaluate_duty(duty_id, proposals[duty_id], legs)
        if duty is not None:
            legal.append(duty)

    best: tuple[Duty, ...] = () 
    best_score = (0,0,0)
    for count in range(1, min(MAX_CREWS, len(legal))+1):
        for group in combinations(legal, count):
            covered: set[str] = set()
            for duty in group:
                if covered.intersection(duty.leg_ids):
                    break 
                covered.update(duty.leg_ids)
            else:
                score = (len(covered), -count , -sum(d.waiting for d in group))
                if score > best_score:
                    best, best_score = group, score 
    return best 


def plan_snapshot(snapshot: str , legs: TimeTable, proposals: Porposals) -> Plan:
    chosen = choose_duty(legs ,proposals)
    covered = {leg_id for duty in chosen for leg_id in duty.leg_ids}
    uncovered = sorted(set(legs) - covered)

    plan : Plan ={
        'snapshot': snapshot,
        'selected': [duty.id for duty in chosen],
        'uncovered':uncovered,
        'status': 'PARTIAL' if uncovered else 'COMPLETE',
    }
    errors = validation_errors(plan , snapshot , legs , proposals)
    if errors:
        raise RuntimeError(f"Invalid Plan for {snapshot}: {";".join(errors)}")

    return plan 


def solve(data: dict) -> dict[str , list[Plan]]:
    legs = {item['id']: Leg(**item) for item in data['legs']}
    proposals = data['proposals']
    plans = [plan_snapshot('base', legs, proposals)]
    for update in data['updates']:
        leg_id = update['leg']
        legs[leg_id] = replace(legs[leg_id], depart= update['depart'], arrive=update['arrive'])
        plans.append(plan_snapshot(update['name'], legs , proposals))

    return {'plans': plans}

