"""Deterministic response selector for a single incoming 2D animation cue."""
from dataclasses import dataclass
from math import isfinite
@dataclass(frozen=True)
class Decision:
    route:str
    lead:float|None
    reason:str

def choose(gaps,room):
    """Three past-to-present screen gap samples, in scene units at 60 fps."""
    if len(gaps)!=3 or not all(isfinite(v) for v in (*gaps,room)) or room<0:
        raise ValueError('Three finite samples and nonnegative free space required')
    a,b,c=gaps
    if c<=0:return Decision('late',0.,'already touching')
    if min(a-b,b-c)<.01:return Decision('watch',None,'no sustained approach')
    speed=.35*(a-b)+.65*(b-c)
    lead=c/speed
    if lead>9:return Decision('watch',lead,'outside cue horizon')
    if lead>=5.5 and room>=.38:return Decision('evade',lead,'space and lead available')
    if lead>=2.8:return Decision('guard',lead,'short response window or limited room')
    return Decision('late',lead,'window closed')

