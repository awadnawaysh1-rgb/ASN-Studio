"""Blue-hour city flats, contact shadows and wind accents for the orthographic stage."""
from random import Random
from math import pi,cos,sin
import bpy
from .rig import make_emission_material
from .combat import iter_action_fcurves

def rgba(hexcode):
    def srgb(byte):
        v=int(byte,16)/255
        return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
    return tuple(srgb(hexcode[i:i+2]) for i in (0,2,4))+(1,)

def mesh(name,layer,shapes):
    pts=[]; polys=[]; colors=[]; slots={}
    for key,y,poly in shapes:
        color=slots.setdefault(key,len(slots))
        polys.append(tuple(range(len(pts),len(pts)+len(poly))))
        pts.extend((x,y,z) for x,z in poly)
        colors.append(color)
    if not pts:return
    data=bpy.data.meshes.new(name)
    data.from_pydata(pts,[],polys)
    for col in slots:data.materials.append(make_emission_material('09.'+col,rgba(col)))
    for face,i in zip(data.polygons,colors):face.material_index=i
    obj=bpy.data.objects.new(name,data)
    layer.objects.link(obj)
    return obj

def ellipse(x,z,rx,rz,n=64):
    return [(x+rx*cos(2*pi*i/n),z+rz*sin(2*pi*i/n)) for i in range(n)]

def rect(x,z,w,h):
    return [(x,z),(x+w,z),(x+w,z+h),(x,z+h)]

def backdrop():
    rng=Random(910)
    for i in range(128):
        u=i/127
        col=''.join(f'{round(a+(b-a)*u**.62):02x}' for a,b in zip((112,124,156),(11,23,49)))
        yield col,6,rect(-9,i*.05,18,.0502)
    for r,col in [(.515,'425777'),(.458,'607996'),(.423,'f5d7aa')]:
        yield col,5+r,ellipse(-2.88,3.02,r,r,96)
    for i in range(65):
        x,z=rng.uniform(-7,7),rng.uniform(2.1,5)
        if (x+2.88)**2+(z-3.02)**2>.29:
            yield '8b9bb3',4.9,rect(x,z,.009,.009)
    for i in range(19):
        x,z=rng.uniform(-7,6),rng.uniform(1.4,3.4)
        w=rng.uniform(.45,2.4)
        yield '536889',4.7,[(x,z),(x+w,z+.012),(x+w*.54,z+.024)]
    for row,(tone,hi) in enumerate([('495e80',1.85),('334766',1.37),('1b2c48',.90)]):
        depth=4.5-row*.95
        x=-7
        while x<7:
            w=rng.uniform(.27,.78)
            h=hi*rng.uniform(.38,.84)+max(0,abs(x)-2)*.18
            if row==1 and 3.2<x<4:h=2.48
            yield tone,depth,rect(x,0,w,h)
            yield tone,depth,rect(x+w*.13,h-.02,w*.46,.10)
            if rng.random()<.36:
                yield tone,depth,rect(x+w*.27,h,.012,.31)
                yield 'f48b66',depth-.02,rect(x+w*.27,h+.31,.02,.017)
            for j in range(1,int(w/.09)):
                for k in range(1,int(h/.105)):
                    if rng.random()<.19:
                        yield rng.choice(['8a9cb2','5a7692','f1af70'] if row else ['647f9a']),depth-.03,rect(x+j*.09,k*.105,.036,.019)
            x+=w+.022
    yield '101f35',2.2,rect(-9,-3,18,3)
    yield '273e56',2.1,rect(-9,-.155,18,.155)
    yield 'a8bac9',2.0,rect(-9,-.012,18,.017)
    for i in range(-12,13):
        x=i*.78
        yield '253a51',1.93,[(x,-.16),(x+.012,-.16),(x*2.4+.035,-2),(x*2.4,-2)]
        yield '577696',1.93,rect(x,-.103,.34,.015)
        if i%3==0:yield 'ffad67',1.92,rect(x,-.103,.16,.015)
    for z in [-.31,-.58,-1.06]:yield '263c55',1.92,rect(-9,z,18,.009)
    for i in range(95):
        x=rng.uniform(-7,7)
        yield '223753',1.90,rect(x,rng.uniform(-1.6,-.175),rng.uniform(.06,.68),.008)

def layer(sc,name):
    group=bpy.data.collections.new(name)
    sc.collection.children.link(group)
    return group

def stage(sc,poses):
    group=layer(sc,'09 | Skyline')
    for name in ('GroundLine','ArenaGround'):
        obj=sc.objects.get(name)
        if obj:obj.hide_viewport=obj.hide_render=True
    mesh('09.Roof',group,backdrop())
    for actor,rows in poses.items():
        shadow=mesh('09.Shadow.'+actor,group,[('091426',.38,ellipse(0,0,1,.046))])
        for f,row in enumerate(rows,1):
            x,_,z=row['hips']
            a,b=(row['foot.'+s+'_end'] for s in 'LR')
            shadow.location=(.5*x+.25*(a[0]+b[0]),0,-.048)
            shadow.scale.x=(.56+.27*abs(a[0]-b[0]))/(1+.65*min(a[2],b[2]))
            shadow.keyframe_insert('location',frame=f)
            shadow.keyframe_insert('scale',frame=f)
        for fc in iter_action_fcurves(shadow.animation_data.action):
            for k in fc.keyframe_points:k.interpolation='LINEAR'
