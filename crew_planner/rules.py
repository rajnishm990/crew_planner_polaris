from dataclasses import dataclass 

from .models import Timetable 

#assgnment specific rules 
MAX_CREWS = 2
MIN_CONNECTION = 15 
MAX_DUTY_DURATION = 90 
MAX_LEGS_PER_DUTY = 3 

@dataclass(frozen=True)
class Duty:
    id: str 
    leg_ids: frozenset[str]
    duration: int 
    waiting: int 


def evaluate_duty(duty_id: str , leg_ids: list[str], legs: Timetable) -> Duty | None:
    if not 1 <= len(leg_ids) <= MAX_LEGS_PER_DUTY:
        return None 
    if len(set(leg_ids))!= len(leg_ids) or any(i not in legs for i in leg_ids):
        return None 


    ordered = [legs[i] for i in leg_ids]
    duration = ordered[-1].arrive - ordered[0].depart 
    if duration > MAX_DUTY_DURATION:
        return None 

    waiting = 0 
    for current , following in zip(ordered, ordered[1:]):
        gap = following.depart - current.arrive 
        if current.destination != following.origin or gap < MIN_CONNECTION:
            return None 
        waiting+=gap 

    return Duty(duty_id, frozenset(leg_ids), duration, waiting)

