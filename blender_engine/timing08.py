"""Resample the baked V5 action locally without moving any contact frame."""
def schedule(events):
    clock={}
    for e in events:
        old=e['hold']
        if not old: continue
        new=max(1,round(e['power']*4))
        e['hold']=new
        e['tail']+=new-old
        if new==old: continue
        start=e['frame']
        end=start+new
        for f in range(start+1,end+16):
            if f in clock: raise ValueError('Overlapping recovery windows')
            if f<=end:
                clock[f]=start
            else:
                u=(f-end)/16
                clock[f]=f+(old-new)*(1-u*u*(3-2*u))
    return clock

def retime(scene,clock):
    from .combat import iter_action_fcurves
    arms=[o for o in scene.objects if o.type=='ARMATURE' and o.animation_data and o.animation_data.action]
    assert len(arms)==2
    channels={}
    for arm in arms:
        n=0
        for fc in iter_action_fcurves(arm.animation_data.action):
            pts=fc.keyframe_points
            if len(pts)!=480 or any(pt.interpolation!='LINEAR' for pt in pts):
                if all(abs(fc.evaluate(f)-fc.evaluate(t))<1e-6 for f,t in clock.items()):
                    continue
                values=[fc.evaluate(clock.get(f,f)) for f in range(1,481)]
                pts.clear()
                pts.add(480)
                for i,v in enumerate(values,1):
                    pts[i-1].co=(i,v)
                    pts[i-1].interpolation='LINEAR'
                fc.update()
                n+=1
                continue
            edits={f:fc.evaluate(t) for f,t in clock.items()}
            for f,v in edits.items():
                assert pts[f-1].co.x==f and pts[f-1].interpolation=='LINEAR'
                pts[f-1].co.y=v
            fc.update()
            n+=1
        assert n>0
        channels[arm.name]=n
    return channels

def protect_face(poses,f,poly):
    # Reject foreground strokes intersecting a conservative head rectangle.
    x,_,z=poses['Volt'][f-1]['head']
    xs,zs=zip(*poly)
    return max(xs)<x-.29 or min(xs)>x+.29 or max(zs)<z-.31 or min(zs)>z+.38
