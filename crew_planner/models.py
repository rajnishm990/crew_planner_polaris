from dataclasses import dataclass 
from typing import TypedDict 


@dataclass(frozen=True)
class Leg:
    
    id: str 
    origin: str 
    destination: str 
    depart: int 
    arrive: int 


class Plan(TypedDict):
    snapshot: str 
    selected: list[str]
    uncovered: list[str]
    status: str 


Timetable = dict[str, Leg]
Proposals = dict[str , list[str]]