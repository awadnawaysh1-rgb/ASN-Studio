"""Measure a two-route animation transition with native body proxies."""
from .physical_motion import ease, Vector, bake
from .choreo09 import blend
from .combat_events import resolve_strike, CombatEventBus
from .combat import iter_action_fcurves

def resolve(arms, key, center, hold):
    body=key=='body'
    a,b=('Volt','Fire') if body else ('Fire','Volt')
    bus=CombatEventBus()
    hit=resolve_strike(bus,arms[a],arms[b],key,'heavy_punch' if body else 'cross_punch',
        range(center-2,center+3),active_window=(center-2,center+2),actor=a,target=b,
        response='hit_reaction',hold=hold,body_padding=.2,tolerance=0)
    if hit is not None:bus.shift_frames(hit,hold)
    return hit,bus.trace()

def sway(pose,offset):
    hip,lean,nod,feet,hands,rolls,wrist=pose
    move=Vector((offset,-.22*offset))
    return (hip+move,lean-24*offset,nod-9*offset,feet,
            {k:v+move for k,v in hands.items()},rolls,wrist)

def branch(samples, distance, clear):
    result={}
    for actor,seq in samples.items():
        frames=[]
        for f in range(1,127):
            if f<=72 or not clear:
                offset=distance*ease((f-59)/13)*(1-ease((f-75)/10))
                pose=sway(seq[f-1],offset) if actor=='Fire' else seq[f-1]
            elif actor=='Fire' and f<85:
                pose=blend(sway(seq[71],distance),seq[99],ease((f-72)/13))
            elif actor=='Volt' and f<85:
                # Release from extension; leave no held frames on the miss.
                t=(f-72)/13
                s=f+3+12*ease(t)
                i=int(s)
                pose=blend(seq[i-1],seq[i],s-i)
            else:
                pose=seq[f+14]
            frames.append(pose)
        result[actor]=frames
    return result

def set_tracks(arms,samples):
    for actor,arm in arms.items():
        bake(arm,samples[actor])

def evaluate_route(scene,arms,samples,distance):
    """Only the reconciled trace may drive sound, freeze or impact ink."""
    from .screen_contact09 import sample,choose_route
    from .combat_events import CombatEvent
    set_tracks(arms,branch(samples,distance,False))
    first,_=resolve(arms,'body',72,3)
    gaps=sample(scene,70,74,'LS_Hand.R','FS_Chest',4)
    route=choose_route(first,gaps)
    if route=='review':raise ValueError('Inconsistent projected onset')
    clear=route!='contact'
    center=98 if clear else 113
    set_tracks(arms,branch(samples,distance,clear))
    hit,event=resolve(arms,'body',72,3)
    actual=sample(scene,70,76,'LS_Hand.R','FS_Chest',4)
    if clear:
        if min(actual.values())<=0:raise ValueError('Late overlap on miss')
        if hit is not None:
            # Use a fresh bus. Do not route the provisional contact to consumers.
            bus=CombatEventBus()
            e=next(e for e in event['events'] if e['type']=='impact')
            bus.emit(CombatEvent('attack_missed',74,e['actor'],e['target'],e['clip'],e['limb'],
                       tuple(e['location']),e['direction'],e['attack_id'],e['target_id'],
                       metadata=dict(reason='projected separation',minimum=min(actual.values()))))
            event=bus.trace()
        hit=None
    elif hit!=72 or actual[72]>0:
        raise ValueError('Contact disappeared after bake')
    counter,reaction=resolve(arms,'counter',center,2)
    projected=sample(scene,center-1,center,'FS_Fist.R','LS_Head',4)
    if counter!=center or projected[center]>0:raise ValueError('Return contact unresolved')
    return dict(distance=distance,route=route,proxy=first,first=None if clear else first,
                final=hit,projected_gap=gaps[72],final_minimum=min(actual.values()),
                counter=counter,trace=event,reply=reaction)

def poles(arm,clear):
    # Sample from the selected B3 action before the final save.
    for fc in iter_action_fcurves(arm.animation_data.action):
        if 'knee_pole.R' not in fc.data_path:continue
        values=[]
        for f in range(1,127):
            t=f+15*ease((f-72)/13) if clear else f
            values.append(fc.evaluate(t))
        pts=fc.keyframe_points
        pts.clear()
        pts.add(126)
        for f,v in enumerate(values,1):
            pts[f-1].co=(f,v)
            pts[f-1].interpolation='LINEAR'
        fc.update()
