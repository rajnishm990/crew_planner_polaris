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


TimeTable = dict[str, Leg]
Porposals = dict[str , list[str]]