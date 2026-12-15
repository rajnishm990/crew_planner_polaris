from .models import Proposals, Timetable
from .rules import MAX_CREWS, evaluate_duty


def validation_errors(plan: object, snapshot: str, legs: Timetable,
                      proposals: Proposals) -> list[str]:
    if not isinstance(plan, dict):
        return ['Plan must be an object']

    errors = []
    if plan.get('snapshot') != snapshot:
        errors.append('Incorrect snapshot label')

    selected = plan.get('selected')
    uncovered = plan.get('uncovered')
    selected_ok = isinstance(selected, list) and all(isinstance(i, str) for i in selected)
    uncovered_ok = isinstance(uncovered, list) and all(isinstance(i, str) for i in uncovered)
    if not selected_ok:
        errors.append('Selected must be a list of duty IDs')
    if not uncovered_ok:
        errors.append('Uncovered must be a list of leg IDs')
    if not selected_ok or not uncovered_ok:
        return errors

    if len(selected) > MAX_CREWS:
        errors.append('Crew limit exceeded')
    if len(selected) != len(set(selected)):
        errors.append('Duplicate duty IDs')

    covered: set[str] = set()
    for duty_id in selected:
        if duty_id not in proposals:
            errors.append(f'Unknown duty: {duty_id}')
            continue
        duty = evaluate_duty(duty_id, proposals[duty_id], legs)
        if duty is None:
            errors.append(f'Illegal duty: {duty_id}')
            continue
        if covered.intersection(duty.leg_ids):
            errors.append(f'Overlapping legs in duty: {duty_id}')
        covered.update(duty.leg_ids)

    expected = set(legs) - covered
    if len(uncovered) != len(set(uncovered)) or set(uncovered) != expected:
        errors.append('Incorrect uncovered legs')
    if plan.get('status') != ('PARTIAL' if expected else 'COMPLETE'):
        errors.append('Incorrect status')

    return errors


def validate_plan(plan: object, snapshot: str, legs: Timetable,
                  proposals: Proposals) -> bool:
    return not validation_errors(plan, snapshot, legs, proposals)
