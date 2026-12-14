"""Phase 09.1. Assemble calibrated controller poses into a new exchange."""
from math import sin, pi
from .physical_motion import Vector, curve, ease, rocker
from functools import lru_cache

BEATS=[('guard',50,1),('body',72,3),('counter',113,2),('evade',151,0),('finish',211,4)]
# Output frame and library sample. Transitions between different moves crossfade in IK space.
RUNS=[
 [(1,1),(7,10),(23,31),(30,38),(40,69),(46,76),(49,79),(50,80),(51,80),(56,88)],
 [(62,251),(67,260),(71,264),(72,265),(75,265),(80,273),(87,282)],
 [(96,121),(103,130),(110,137),(112,139),(113,140),(115,140),(120,148),(130,164)],
 [(137,189),(143,199),(149,207),(151,209),(157,216),(165,227),(171,234)],
 [(185,351),(193,359),(200,365),(206,370),(210,373),(211,374),(215,374),(224,384),(237,401),(258,428),(282,461),(300,476)]]

def blend(a,b,u):
    if isinstance(a,dict):return {s:blend(a[s],b[s],u) for s in a}
    if isinstance(a,tuple):return tuple(blend(x,y,u) for x,y in zip(a,b))
    return a+(b-a)*u

def schedule(f):
    last=None
    for points in RUNS:
        if f<points[0][0]:
            i,j=points[0]
            return last[1],j,ease((f-last[0])/(i-last[0]))
        if f<=points[-1][0]:
            for (l,a),(r,b) in zip(points,points[1:]):
                if l<=f<=r:
                    t=a+(f-l)*(b-a)/(r-l)
                    return int(t),min(480,int(t)+1),t-int(t)
        last=points[-1]
    raise ValueError(f)

def sync_rear_pole(arm):
    from .combat import iter_action_fcurves
    for fc in iter_action_fcurves(arm.animation_data.action):
        if 'knee_pole.R' not in fc.data_path:continue
        values=[blend(fc.evaluate(a),fc.evaluate(b),u) for a,b,u in map(schedule,range(1,301))]
        pts=fc.keyframe_points
        pts.clear()
        pts.add(len(values))
        for f,v in enumerate(values,1):
            pts[f-1].co=(f,v)
            pts[f-1].interpolation='LINEAR'
        fc.update()

def sequence(name,read):
    @lru_cache(None)
    def sample(i):return read(i)
    def pose(f):
        a,b,u=schedule(f)
        return blend(sample(a),sample(b),u)
    result=[]
    for f in range(1,301):
        hip,tilt,nod,feet,hands,rolls,wrist=pose(f)
        # Replant the stance rather than dragging the toes between library poses.
        if name=='Volt':
            steps=[('.L',52,59,-.42,-.145),('.R',59,66,-1.54,-1.71),
                   ('.L',79,88,-.145,-.42),('.R',88,97,-1.71,-1.54),
                   ('.L',169,178,-.31,.135),('.R',178,188,-1.43,-.80)]
        else:
            steps=[('.L',83,96,.65,.63),('.L',168,183,.65,.55)]
        for side,start,end,x,y in steps:
            if start-7<=f<=min(193,end+7) and (name=='Volt' or start<=f<=end):
                u=min(1,max(0,(f-start)/(end-start)))
                feet[side]=rocker(name=='Volt',side,x+(y-x)*ease(u),rolls[side],.10*sin(pi*u)**2)
        if name=='Volt' and 182<=f<=247:
            # Pause the physical clock during the four shared held repeats.
            t=f-min(4,max(0,f-211))
            lift=max(0,1-((t-211)/18)**2)*.43
            load=curve(t,[(182,0),(189,-.18),(193,0),(229,0),(233,-.14),(243,0)])
            dx=curve(t,[(182,0),(190,-.18),(193,-.175),(211,-.116),(229,.115),(243,0)])
            delta=Vector((dx,lift+load))
            if 193<t<229:
                # The hip follows a ballistic arc on the unpaused clock.
                q=(t-193)/36
                delta.y=1.07+.06*q+4*.57*q*(1-q)-hip.y
            hip+=delta
            for side in hands:hands[side]+=delta
            if 193<t<229:
                feet['.R']+=Vector((-.96*lift,1.53*lift))
                feet['.L'].y+=lift*.52*min(1,abs(t-211)/6)
        result.append((hip,tilt,nod,feet,hands,rolls,wrist))
    return result
