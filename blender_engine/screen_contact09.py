"""Convex silhouette gate for the orthographic XZ animation reference."""
from mathutils import Vector
from mathutils.geometry import convex_hull_2d
import bpy

def outline(obj,graph):
    evaluated=obj.evaluated_get(graph)
    mat=evaluated.matrix_world
    pts=[Vector((p.x,p.z)) for p in (mat@v.co for v in evaluated.data.vertices)]
    assert len(pts)>2
    return [pts[i] for i in convex_hull_2d(pts)]

def axis_gap(a,b):
    gaps=[]
    for poly in (a,b):
        for u,v in zip(poly,poly[1:]+poly[:1]):
            edge=v-u
            if edge.length_squared<1e-14:continue
            n=Vector((-edge.y,edge.x)).normalized()
            x=[n.dot(w) for w in a]
            y=[n.dot(w) for w in b]
            gaps.append(max(min(x)-max(y),min(y)-max(x)))
    return max(gaps)

def sample(scene,first,last,limb,target,substeps=1):
    if scene.camera.data.type!='ORTHO' or abs(scene.camera.matrix_world.to_3x3().col[2].y)<.99999:
        raise ValueError('Use a front orthographic camera')
    if substeps<1 or first>last:raise ValueError('Invalid sample range')
    a,b=scene.objects[limb],scene.objects[target]
    previous=(scene.frame_current,scene.frame_subframe)
    result={}
    try:
        for k in range(first*substeps,last*substeps+1):
            frame,part=divmod(k,substeps)
            scene.frame_set(frame,subframe=part/substeps)
            graph=bpy.context.evaluated_depsgraph_get()
            result[k/substeps]=axis_gap(outline(a,graph),outline(b,graph))
    finally:
        scene.frame_set(previous[0],subframe=previous[1])
    return result

def choose_route(first,gaps):
    visible=next((f for f in sorted(gaps) if gaps[f]<=0 and float(f).is_integer()),None)
    if first is None and visible is not None:
        return 'review'
    if first is None:return 'clear'
    if first==visible:return 'contact'
    if visible is None and min(gaps.values())>0:return 'near_miss'
    return 'review'
