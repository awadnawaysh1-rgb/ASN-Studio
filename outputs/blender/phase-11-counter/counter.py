from pathlib import Path
import sys,math,bpy,json,runpy
from mathutils import Vector,Matrix
p=Path(__file__).resolve().parent
root=p.parents[2]
screen=runpy.run_path(str(root/'blender_engine/screen_contact09.py'))
mode,tag=sys.argv[-2:]
assert tag in ('Early','Tight','Late')
dst=p/'v2'/tag
file=dst/'Counter.blend'
src=p.parent/'phase-11-choice'/tag/'Choice.blend'
bpy.ops.wm.open_mainfile(filepath=str(file if mode=='verify' else src),load_ui=False)
s=bpy.context.scene
O=s.objects
fire=O['FireStickman_Rig']
volt=O['LightningStickman_Rig']
def pos(name):
    return O[name].matrix_world.translation.copy()
sys.path.insert(0,str(root))
from blender_engine.combat import iter_action_fcurves

from dataclasses import asdict
from math import cos,pi,radians
def ease(t):
    return .5-.5*cos(pi*max(0,min(1,t)))
def weight(n,start,peak,release,end):
    return ease((n-start)/(peak-start))*(1-ease((n-release)/(end-release)))
def tracks(o):
    return list(iter_action_fcurves(o.animation_data.action))
def shift(rig,k,n,x,z):
    ctl=rig.pose.bones[k]
    m=rig.matrix_world@ctl.matrix
    m.translation+=Vector((x,0,z))
    ctl.matrix=rig.matrix_world.inverted()@m
    ctl.keyframe_insert('location',frame=n)
def tilt(fire,k,n,degrees):
    b=fire.pose.bones
    bpy.context.view_layer.update()
    ctl=b[k]
    old=ctl.rotation_quaternion.copy()
    m=Matrix.Rotation(radians(degrees),4,'Y')@fire.matrix_world@ctl.matrix
    m.translation=fire.matrix_world@ctl.head
    ctl.matrix=fire.matrix_world.inverted()@m
    if old.dot(ctl.rotation_quaternion)<0:ctl.rotation_quaternion.negate()
    ctl.keyframe_insert('rotation_quaternion',frame=n)

route=s['response']
hit={'evade':79,'guard':82,'late':None}[route]
start=74 if route=='evade' else 75
def gap(k):
    g=bpy.context.evaluated_depsgraph_get()
    return screen['axis_gap'](screen['outline'](O['FS_Fist.L'],g),screen['outline'](O[k],g))
if hit and mode!='verify':
    for rig in [volt,fire]:
        for fc in tracks(rig):
            values={}
            for n in range(start,96):
                end=75 if rig==volt else 83
                t=start+(end-start)*min(1,(n-start)/(hit-start))
                if n>hit+1:t=end+(95-end)*(n-hit-1)/(94-hit)
                values[n]=fc.evaluate(t)
            for n,v in values.items():
                fc.keyframe_points.insert(n,v,options={'FAST'}).interpolation='LINEAR'
            fc.update()
    for n in range(start+1,96):
        s.frame_set(n)
        w=weight(n,start,hit,hit+1,hit+10)
        u=weight(n,hit-4,hit,hit+1,hit+8)
        r=weight(n,hit+1,hit+5,hit+6,95)
        tilt(fire,'spine',n,-31*w)
        tilt(fire,'head',n,16*w)
        tilt(volt,'spine',n,-17*r)
        tilt(volt,'head',n,-12*r)
        pull=weight(n,start,start+3,hit+2,hit+7)
        shift(volt,'hand_IK.R',n,-.27*r-.12*pull,.15*r-.34*pull)
        shift(fire,'hand_IK.R',n,-.45*w,.32*w)
        bpy.context.view_layer.update()
        settle=ease((n-start)/4)
        shift(fire,'elbow_pole.L',n,-.36*settle,2.65*settle)
        bpy.context.view_layer.update()
        target=pos('LS_Head')+Vector((.447,0,-.04))
        origin=pos('FS_Fist.L')
        wanted=origin.lerp(target,u)
        wanted.z+=.37*ease((n-hit-1)/8)+.095*math.sin(pi*u)
        for i in range(5):
            diff=wanted-pos('FS_Fist.L')
            shift(fire,'hand_IK.L',n,diff.x,diff.z)
            bpy.context.view_layer.update()
    s.frame_set(hit)
    point=pos('FS_Fist.L')
    for j,color in enumerate([(1,.22,.015,1),(1,.84,.31,1)]):
        mat=bpy.data.materials.new('Counter amber')
        mat.use_nodes=True
        nt=mat.node_tree
        node=nt.nodes.new('ShaderNodeEmission')
        node.inputs[0].default_value=color
        node.inputs[1].default_value=2
        nt.links.new(node.outputs[0],nt.nodes['Material Output'].inputs[0])
        verts=[]; faces=[]
        for i in range(j,16,2):
            a=i*math.pi/8+.19
            length=.22+.23*(.5+.5*math.cos(37*i))
            faces.append(tuple(range(len(verts),len(verts)+4)))
            for x,z in [(.04,0),(.14,.023), (length,0),(.14,-.018)]:
                verts.append((x*math.cos(a)-z*math.sin(a),0,x*math.sin(a)+z*math.cos(a)))
        mesh=bpy.data.meshes.new('Cinder')
        mesh.from_pydata(verts,[],faces)
        ob=bpy.data.objects.new('11.2.Cinder',mesh)
        s.collection.objects.link(ob)
        mesh.materials.append(mat)
        ob.location=(point.x-.13,-.62,point.z)
        for t,size in [(-1,0),(0,.75),(1,1.15),(2,.46),(3,0)]:
            ob.scale=(size,1,size)
            ob.keyframe_insert('scale',frame=hit+t)
    s['counter_frame']=hit
    s.frame_set(hit)
    if mode=='render':
        dst.mkdir(parents=True,exist_ok=True)
        assert not file.exists()
        bpy.ops.wm.save_as_mainfile(filepath=str(file))
if not hit:
    assert route=='late' and 'counter_frame' not in s
    print('No counter on late response')
else:
    assert s['counter_frame']==hit
    rows=[]
    for j in range(75*4,95*4+1):
        s.frame_set(j//4,subframe=(j%4)/4)
        rows.append([j/4]+[round(gap(k),5) for k in ['LS_Head','LS_Hand.R','LS_Forearm.R','LS_UpperArm.R','LS_TorsoUpper','LS_Hand.L','LS_Forearm.L']])
    assert [row[0] for row in rows if row[1]<=0]==[hit+j/4 for j in range(5)]
    assert min(min(row[2:]) for row in rows)>0 and min(row[1] for row in rows)>-.005
    pairs=[('FS_Elbow.L','LS_Hand.R'),('FS_Forearm.L','LS_Head'),('FS_Forearm.L','LS_Hand.R'),('FS_Head','LS_Head')]
    clear=[min(screen['sample'](s,76,94,a,b,4).values()) for a,b in pairs]
    print('Clearance',clear)
    assert min(clear)>0
    if mode=='verify':
        assert json.loads((dst/'samples.json').read_text())==rows
    if mode=='render':
        (dst/'samples.json').write_text(json.dumps(rows))
    print('PASS',mode,route,hit,flush=True)
    if mode in ('render','preview'):
        for n in (range(60,96) if mode=='render' else [hit-2,hit,hit+5,94]):
            s.frame_set(n)
            s.render.filepath=str(dst/mode/f'{n:04}.png')
            bpy.ops.render.render(write_still=True)

