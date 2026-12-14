"""Local branch preview. Render only the marked 36-frame exchange."""
from pathlib import Path
import sys,math,bpy,json,runpy
from mathutils import Vector,Matrix
p=Path(__file__).resolve().parent
root=p.parents[2]
screen=runpy.run_path(str(root/'blender_engine/screen_contact09.py'))
bpy.ops.wm.open_mainfile(filepath=str(p.parent/'phase-10-reactions/Reactions.blend'),load_ui=False)
s=bpy.context.scene
O=s.objects
fire=O['FireStickman_Rig']
volt=O['LightningStickman_Rig']
b=fire.pose.bones
def pos(name):
    return O[name].matrix_world.translation.copy()
def gap(target):
    graph=bpy.context.evaluated_depsgraph_get()
    return screen['axis_gap'](screen['outline'](O['LS_Hand.R'],graph),screen['outline'](O[target],graph))

sys.path.insert(0,str(root))
from blender_engine.combat import iter_action_fcurves
from blender_engine.choice11 import choose
from dataclasses import asdict
from math import cos,pi,radians
mode,frame,room,tag=sys.argv[-4:]
assert mode in ('audit','preview','render','verify') and tag.isalnum()
frame=int(frame)
room=float(room)
assert 63<=frame<=71
s.frame_start=60
s.frame_end=95
s.render.resolution_percentage=50
samples=[]
for n in range(frame-2,frame+1):
    s.frame_set(n)
    samples.append(gap('FS_Chest'))
decision=choose(samples,room)
route=decision.route
print(tag,route,samples,decision.lead,flush=True)
if route=='watch':raise ValueError('No response triggered yet')
def ease(t):
    return .5-.5*cos(pi*max(0,min(1,t)))
def weight(n,start,peak,release,end):
    return ease((n-start)/(peak-start))*(1-ease((n-release)/(end-release)))
def tracks(o):
    return list(iter_action_fcurves(o.animation_data.action))
def rewrite(rig):
    # Only the review segment is played. Compress the extension on the two non-hit routes.
    for fc in tracks(rig):
        if rig==fire and not any(x in fc.data_path for x in ['spine','head','hand_IK','elbow_pole']):continue
        values={}
        for n in range(72,96):
            if rig==fire:
                t=ease((n-74)/17)
                values[n]=(1-t)*fc.evaluate(72)+t*fc.evaluate(91) if n<91 else fc.evaluate(n)
            else:
                hold=1 if route=='guard' else 0
                source=n if n<=72+hold else n+(5-hold)*(1-ease((n-74)/17))
                values[n]=fc.evaluate(source)
        for n,value in values.items():
            key=fc.keyframe_points.insert(n,value,options={'FAST'})
            key.interpolation='LINEAR'
        fc.update()
def shift(rig,k,n,x,z):
    ctl=rig.pose.bones[k]
    m=rig.matrix_world@ctl.matrix
    m.translation+=Vector((x,0,z))
    ctl.matrix=rig.matrix_world.inverted()@m
    ctl.keyframe_insert('location',frame=n)
def tilt(k,n,degrees):
    bpy.context.view_layer.update()
    ctl=b[k]
    old=ctl.rotation_quaternion.copy()
    m=Matrix.Rotation(radians(degrees),4,'Y')@fire.matrix_world@ctl.matrix
    m.translation=fire.matrix_world@ctl.head
    ctl.matrix=fire.matrix_world.inverted()@m
    if old.dot(ctl.rotation_quaternion)<0:ctl.rotation_quaternion.negate()
    ctl.keyframe_insert('rotation_quaternion',frame=n)
dest=p/tag
file=dest/'Choice.blend'
if mode=='verify':
    bpy.ops.wm.open_mainfile(filepath=str(file),load_ui=False)
    s=bpy.context.scene
    O=s.objects
    assert s['response']==route
else:
    if route!='late':
        for n in range(73,87):
            ink=O.get(f'09.Ink.{n:03}')
            if ink:
                ink.animation_data_clear()
                ink.hide_viewport=ink.hide_render=True
        rewrite(volt)
        rewrite(fire)
        for n in range(frame+1,91):
            s.frame_set(n)
            sway=weight(n,frame if route=='evade' else max(frame,68),72,75,90)
            if route=='evade':
                tilt('spine',n,17*sway)
                tilt('head',n,-10*sway)
                shift(fire,'hand_IK.L',n,.36*sway,.12*sway)
                shift(fire,'hand_IK.R',n,.14*sway,.20*sway)
            else:
                tilt('spine',n,6*sway)
                tilt('head',n,-5*sway)
                shift(fire,'hand_IK.L',n,.175*sway,-.46*sway)
                shift(fire,'hand_IK.R',n,-.19*sway,.27*sway)
                stop=weight(n,69,71,73,81)
                shift(volt,'hand_IK.R',n,-.222*stop,0)
        if route=='guard':
            s.frame_set(72)
            center=(pos('LS_Hand.R')+pos('FS_Fist.L'))*.5
            for i in range(3):
                original=O.get(f'09.Ink.{52+i:03}')
                if not original:continue
                copy=original.copy()
                copy.animation_data_clear()
                copy.name=f'11.Parry.{i}'
                original.users_collection[0].objects.link(copy)
                copy.scale=(.68,1,.68)
                copy.location=(center.x-.68*.47245,0,center.z-.68*1.82705)
                for f,hidden in [(72+i,True),(73+i,False),(74+i,True)]:
                    copy.hide_render=copy.hide_viewport=hidden
                    for attr in ['hide_render','hide_viewport']:copy.keyframe_insert(attr,frame=f)
    s['response']=route
    s['decision_frame']=frame
    s['available_space']=room
    s['lead_estimate']=decision.lead
    s.frame_set(72)
    if mode=='render':
        dest.mkdir(exist_ok=True)
        assert not file.exists()
        s.render.filepath='//frames/'
        bpy.ops.wm.save_as_mainfile(filepath=str(file))
rows=[]
for j in range(68*4,81*4+1):
    s.frame_set(j//4,subframe=(j%4)/4)
    row={'frame':j/4}
    for obj in ['FS_Chest','FS_Fist.L','FS_Forearm.L','FS_UpperArm.L','FS_Head','FS_Waist','FS_Pelvis','FS_Elbow.L','FS_Wrist.L','FS_Fist.R','FS_Forearm.R']:
        row[obj]=round(gap(obj),5)
    row['x']=round(pos('LS_Hand.R').x,5)
    rows.append(row)
mins={k:min((x[k],x['frame']) for x in rows) for k in rows[0] if k.startswith('FS_')}
print(mins,flush=True)
print([(x['frame'],x['x'],x['FS_Chest'],x['FS_Fist.L']) for x in rows if 70<=x['frame']<=76 and x['frame'].is_integer()],flush=True)

touch=[(x['frame'],k) for x in rows for k in mins if x[k]<=0]
expected={'guard':'FS_Fist.L','late':'FS_Chest','evade':None}[route]
if expected:
    assert touch and touch[0]==(72,expected) and all(k==expected for _,k in touch),touch
else:assert not touch,touch
clock=[x['x'] for x in rows if x['frame'] in (72,73,74,75)]
assert sum(abs(x-clock[0])<.0001 for x in clock)-1=={'late':3,'guard':1,'evade':0}[route]
if mode!='verify':
    dest.mkdir(exist_ok=True)
    report=dict(decision=asdict(decision),read_frame=frame,room=room,history=samples,mins=mins,first=touch[:1],clock=clock,quarter_frames=rows)
    (dest/'measure.json').write_text(json.dumps(report,indent=2))
else:
    assert json.loads((dest/'measure.json').read_text())['quarter_frames']==rows
    print('REOPEN PASS',tag)
if mode in ('preview','render'):
    for n in ([72,74,80] if mode=='preview' else range(60,96)):
        s.frame_set(n)
        path=dest/mode/f'{n:04}.png'
        if path.exists():continue
        s.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)

