"""Planar physical refinement of sampled ASN actions. Coordinates in world XZ."""
from math import radians,cos,sin,hypot,sqrt,atan2,degrees
from mathutils import Matrix,Vector
from .combat import iter_action_fcurves


def ease(t):
    t=max(0,min(t,1))
    return t*t*(3-2*t)


def curve(f,points):
    """Cubic Hermite interpolation with zero slope at local reversals."""
    if f<=points[0][0]:
        return points[0][1]
    def slope(i):
        if i==0 or i==len(points)-1:
            return 0
        x,y=points[i]
        l,u=points[i-1]
        r,v=points[i+1]
        a,b=(y-u)/(x-l),(v-y)/(r-x)
        return 2*a*b/(a+b) if a*b>0 else 0
    for i,((a,x),(b,y)) in enumerate(zip(points,points[1:])):
        if f<=b:
            t=(f-a)/(b-a)
            return x+(y-x)*ease(t)+(b-a)*t*(1-t)*((1-t)*slope(i)-t*slope(i+1))
    return points[-1][1]


def sample_path(f,points):
    return Vector(tuple(curve(f,[(p[0],p[i]) for p in points]) for i in range(1,len(points[0]))))


def arc(f,path,a,b):
    """Blend into an authored path with a compact envelope."""
    if not path[0][0]<=f<=path[-1][0]:
        return a
    w=min(ease((f-path[0][0])/b),ease((path[-1][0]-f)/b))
    return a.lerp(sample_path(f,path),w)


def smooth(rows,f,key,width=3):
    return sum((Vector(rows[min(len(rows),max(1,f+i))-1][key])*(width+1-abs(i))
                for i in range(-width,width+1)),Vector())/((width+1)**2)


def rocker(volt,side,pivot,angle,clearance=0):
    """Sole profile sampled from the fixed meshes by tests/measure_sole_profiles.py."""
    sole=[(-15,.1283),(0,.138),(10,.1541),(20,.1757),(30,.1983),(40,.2185),(50,.2346)] if volt else [
        (-52,.1464),(-44,.1212),(-40,.1077),(-36,.0949),(-32,.082),(-30,.076),(-20,.076),(0,.076)]
    z=curve(angle,sole)+.0015+clearance
    sign=1 if side=='.L' else -1
    dx=sign*(.15*cos(radians(angle))-.08*sin(radians(angle))) if volt else 0
    return Vector((pivot-dx,z))


def cap_reach(point,origin,radius):
    d=point-origin
    return point if d.length<=radius else origin+d.normalized()*radius


def basis_channels(arm,poses):
    """Convert world-space targets into rest-relative channels on the existing action.
    Assumes an upright root with planar translation and the standard parenting.
    """
    bones=arm.data.bones
    rests={n:b.matrix_local.copy() for n,b in bones.items()}
    inv={n:m.inverted() for n,m in rests.items()}
    inv_world=arm.matrix_world.inverted()
    facing=1 if arm.scale.x>0 else -1
    def local(p):
        return inv_world@Vector((p.x,0,p.y))
    def rot(a):
        return Matrix.Rotation(radians(a),3,'Y')
    def length(upper,lower,s):
        return bones[upper+s].length+bones[lower+s].length
    def rest(n):
        return rests[n].translation
    def relative(n,q):
        return (inv[n].to_3x3()@q@rests[n].to_3x3()).to_quaternion()
    result={}
    for f,pose in enumerate(poses,1):
        pelvis,lean,nod,feet,hands,rolls,pose_wrist=pose
        hip=local(pelvis)
        hq=rot(lean*.55)
        sq=rot(lean)
        for s in ('.L','.R'):
            foot=local(feet[s])
            joint=hq@(rest('thigh'+s)-rest('hips'))
            r=length('thigh','shin',s)*.986
            if feet[s].y<.26:
                dx=foot.x-hip.x-joint.x
                if abs(dx)<r:
                    hip.z=min(hip.z,foot.z+sqrt(r*r-dx*dx)-joint.z)
        root=hip-rest('hips')
        spine=hip+hq@(rest('spine')-rest('hips'))
        channels={'root':(inv['root'].to_3x3()@root,None),
                  'hips':(Vector(),relative('hips',hq)),
                  'spine':(Vector(),relative('spine',hq.inverted()@sq)),
                  'head':(Vector(),relative('head',sq.inverted()@rot(nod)))}
        for s in ('.L','.R'):
            foot=local(feet[s])
            joint=hip+hq@(rest('thigh'+s)-rest('hips'))
            foot=cap_reach(foot,joint,length('thigh','shin',s)*.986)
            k='foot_IK'+s
            channels[k]=(inv[k].to_3x3()@(foot-rest(k)-root),
                         relative(k,rot(rolls[s]*(1 if s=='.L' else -1))))
            if s=='.L':
                # Lead the knee through chamber and extension instead of folding below the kick.
                pole='knee_pole.L'
                d=(foot-joint).normalized()
                pole_point=joint+Vector((-d.z,.06,d.x))*1.4
                channels[pole]=(inv[pole].to_3x3()@(pole_point-rest(pole)-root),None)
            k='hand_IK'+s
            shoulder=spine+sq@(rest('upper_arm'+s)-rest('spine'))
            hand=cap_reach(local(hands[s]),shoulder,length('upper_arm','forearm',s)*.981)
            # Keep bend targets clear of the arm axis when the wrist crosses the torso.
            rel=hand-shoulder
            if rel.length < .245:
                hand=shoulder+rel.normalized()*.245
            pole='elbow_pole'+s
            axis=(rest(k)-rest('upper_arm'+s)).normalized()
            dv=(hand-shoulder).normalized()
            bend=Vector((dv.z,.26 if s=='.L' else -.26,-dv.x))
            destination=shoulder+bend*1.3
            channels[pole]=(inv[pole].to_3x3()@(destination-rest(pole)-root),None)
            angle=atan2(axis.z*dv.x-axis.x*dv.z,axis.dot(dv))
            if s=='.R':
                angle+=radians(pose_wrist)
            q=Matrix.Rotation(angle,3,'Y')
            channels[k]=(inv[k].to_3x3()@(hand-rest(k)-root),relative(k,q))
        for n,(loc,q) in channels.items():
            values=result.setdefault(n,[])
            if q and values and q.dot(values[-1][1])<0:
                q.negate()
            values.append((loc,q))
    return result


def bake(arm,poses):
    channels=basis_channels(arm,poses)
    action=arm.animation_data.action
    for side in ('.L','.R'):
        arm.pose.bones['elbow_pole'+side].keyframe_insert('location',frame=1)
    used=set()
    for fc in iter_action_fcurves(action):
        for n,values in channels.items():
            prefix=arm.pose.bones[n].path_from_id()+'.'
            if not fc.data_path.startswith(prefix):
                continue
            channel=fc.data_path[len(prefix):]
            if channel not in ('location','rotation_quaternion'):
                continue
            dim=int(channel=='rotation_quaternion')
            if values[0][dim] is None:
                continue
            pts=fc.keyframe_points
            pts.clear()
            pts.add(len(poses))
            pts.foreach_set('co',[v for i,p in enumerate(values,1) for v in (i,p[dim][fc.array_index])])
            for pt in pts:
                pt.interpolation='LINEAR'
            fc.update()
            used.add(n)
    if used!=set(channels):
        raise RuntimeError(set(channels)-used)
    action.name=action.name.replace('V3','V4')
