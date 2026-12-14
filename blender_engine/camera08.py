"""Bounded camera impulse and release-only upper body follow-through."""
from math import exp, sin, cos, pi, radians

def ease(u):
    u=max(0,min(1,u))
    return u*u*(3-2*u)

def lens(e,t):
    p=e['power']
    push=ease((t+12)/14)*(1-ease((t-5)/23))
    wave=p*p*exp(-.245*max(0,t-1))*(1-ease((t-8)/5)) if t>0 else 0
    # Units are fractions of horizontal field width.
    return (1+(.045+.155*p)*push,
            e['direction']*.007*wave*cos(1.51*(t-1)),
            .0036*wave*sin(1.81*t))

def response(e,t):
    age=t-e['hold']
    def pulse(delay):
        a=age-delay
        if not 0<a<16:return 0
        return sin(a*pi/8)*exp(-.128*a)*(1-ease((a-12)/4))
    lean={'guard':1.4,'counter':3.8,'body':-5.4,'finish':6.0}[e['name']]
    return lean*pulse(0), (0 if e['name']=='guard' else lean*1.15*pulse(2))

def animate(scene,events):
    from mathutils import Quaternion
    from .combat import iter_action_fcurves
    cam=scene.camera
    center=cam.location.copy()
    width=cam.data.ortho_scale
    assert not cam.animation_data and not cam.data.animation_data
    frames={}
    for e in events:
        if not e['power']:continue
        target='FireStickman_Rig' if e['actor']=='Volt' else 'LightningStickman_Rig'
        arm=scene.objects[target]
        curves=list(iter_action_fcurves(arm.animation_data.action))
        for t in range(-12,29):
            f=e['frame']+t
            zoom,dx,dz=lens(e,t)
            x,z=e['center']
            cam.location.x=center.x+(x-center.x)*(1-1/zoom)+dx*width
            cam.location.z=center.z+(z-center.z)*(1-1/zoom)*.44+dz*width
            cam.data.ortho_scale=width/zoom
            cam.keyframe_insert('location',frame=f)
            cam.data.keyframe_insert('ortho_scale',frame=f)
            lean,nod=response(e,t)
            frames[f]=dict(zoom=zoom,shake_px=[1920*dx,1920*dz],lean=lean,nod=nod,target=target)
            for name,angle in [('spine',lean),('head',nod)]:
                if abs(angle)<1e-8:continue
                bone=arm.pose.bones[name]
                path=bone.path_from_id()+'.rotation_quaternion'
                c=sorted([a for a in curves if a.data_path==path],key=lambda a:a.array_index)
                assert len(c)==4 and all(len(a.keyframe_points)==480 for a in c)
                q=Quaternion([a.evaluate(f) for a in c])
                basis=bone.bone.matrix_local.to_quaternion()
                side=e['direction']*(1 if arm.scale.x>0 else -1)
                tilt=Quaternion((0,1,0),radians(angle*side))
                result=(basis.inverted() @ tilt @ basis @ q).normalized()
                for a,v in zip(c,result):
                    pt=a.keyframe_points[f-1]
                    assert pt.co.x==f
                    pt.co.y=v
        for fc in curves:fc.update()
    for obj in (cam,cam.data):
        for fc in iter_action_fcurves(obj.animation_data.action):
            for key in fc.keyframe_points:key.interpolation='LINEAR'
            fc.update()
    return frames
