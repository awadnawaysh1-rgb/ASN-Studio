"""Trace-driven XZ effects for a locked orthographic fight. No rig mutations."""
from math import sin, cos, pi, sqrt
from random import Random

POWER = dict(guard=.35, counter=.62, body=.78, finish=1.0)

def plan(trace, duplicates):
    result = []
    for name, group in trace.items():
        events = group['events']
        e, = [x for x in events if x['type'] in ('impact','attack_missed')]
        f = e['frame']
        miss = e['type']=='attack_missed'
        stops = [x for x in events if x['type']=='hit_stop']
        if miss:
            assert not stops and f not in duplicates
            hold = 0
        else:
            stop, = stops
            hold = stop['metadata']['hold']
            assert stop['frame']==f and f not in duplicates
            assert all(i in duplicates for i in range(f+1,f+hold+1))
            assert f+hold+1 not in duplicates
        power = 0 if miss else POWER[name]
        result.append(dict(name=name,frame=f,actor=e['actor'],tip=e['limb']+'_end',
            center=e['location'][::2],direction=e['direction'],hold=hold,power=power,
            tail=4 if miss else hold+round(5+8*power)))
    return result

def geometry(event, poses, frame):
    """Yield (ink, depth, polygon). Local phase is measured from first touch."""
    t = frame-event['frame']
    if t < -5 or t > event['tail']:
        return
    power, sign = event['power'],event['direction']
    color = 'ice' if event['actor']=='Volt' else 'amber'
    x,z = event['center']
    rnd = Random(event['frame'])
    if power and t==0:
        return
    # Tapered ribbons sampled from the moving wrist or ankle.
    if t<0 or not power:
        if not power:
            # Leave a fading air wake above the flame while the tip decelerates.
            for j in range(2):
                path = [poses[event['actor']][frame-1-i][event['tip']][::2] for i in range(11)]
                for i,((a,b),(c,d)) in enumerate(zip(path,path[1:])):
                    def edge(k,u,v,side):
                        width=.015*sin(pi*k/10)*(1-(t+5)/12)
                        return (u-sign*.028*k,v+.27+j*.075+.014*t+side*width)
                    yield ('white' if not j else 'amber'),.46+j*.01,[
                        edge(i,a,b,-1),edge(i,a,b,1),edge(i+1,c,d,1),edge(i+1,c,d,-1)]
        trail = [poses[event['actor']][frame-1-i][event['tip']][::2] for i in range(5)]
        for j,offset in enumerate([.06,-.065,.12]):
            for i,((a,b),(c,d)) in enumerate(zip(trail,trail[1:])):
                length = sqrt((a-c)**2+(b-d)**2)
                if length<.012:
                    continue
                w = (.023 if j==0 else .012)*(4-i)/4
                h = w*(3-i)/(4-i)
                yield (color if j else 'white',.48+j*.02,[(a,b+offset-w),(a,b+offset+w),(c,d+offset+h),(c,d+offset-h)])
        return
    hold = event['hold']
    age = max(0,t-hold)
    size = .32+.78*power
    def pt(a,r,ratio=1):
        return x+sign*cos(a)*r*ratio,z+sin(a)*r
    def shard(a,r,length,width,fall=0):
        u,v = pt(a,r)
        v-=fall
        dx,dz = sign*cos(a),sin(a)
        return [(u,v),(u+dx*length*.3-dz*width,v+dz*length*.3+dx*width),
                (u+dx*length,v+dz*length),(u+dx*length*.3+dz*width,v+dz*length*.3-dx*width)]
    if t<=hold:
        if t==1 and power>.5:
            yield 'night',1.4,[(-9,-4),(9,-4),(9,6),(-9,6)]
        # Vanishing-point strokes run behind the fighters.
        for i in range(int(22+power*32)):
            a = (i+rnd.random())*2*pi/int(22+power*32)
            r = rnd.uniform(1.7,4.5)+.35*(t-1)
            yield ('slate' if i%5 else color),.85,shard(a,r,4,.004+.024*rnd.random()*power)
        for i in range(14):
            a = (i+rnd.random()*.6)*pi/7
            length = size*rnd.uniform(.25,1.17)*(1 if t==1 else .5)
            yield color,-.68,shard(a,.105+.09*(t-1),length,.038*size)
            yield 'white',-.72,shard(a,.105+.09*(t-1),length*.78,.016*size)
        if t==1:
            for a in (0,pi/2,pi,3*pi/2):
                yield 'white',-.8,shard(a,0,.26*size,.045*size)
    # Asymmetric shock front. Break the ellipse into tapered arcs.
    if power>.4 and t>=2 and age<=6:
        radius = (.32+.24*(t-2)**.83)*size
        for a,b,scale,ink in [(-1.37,1.25,1,'white'),(-1.12,.53,1.18,color),(1.92,3.88,.88,color)]:
            for i in range(26):
                def vertex(k,side):
                    u=k/26
                    return pt(a+u*(b-a),radius*scale+side*.027*sin(pi*u)*(1-age/7),.58)
                yield ink,-.55 if a<0 else .54,[vertex(i,-1),vertex(i,1),vertex(i+1,1),vertex(i+1,-1)]
    # Delayed splinters move independently of frozen poses.
    if t>=2:
        rng = Random(event['frame']+17)
        for i in range(int(9+17*power)):
            a = rng.uniform(-1.47,1.47) if i%3 else rng.uniform(0,2*pi)
            dt=t-1-i%3
            speed = rng.uniform(.055,.20)
            life = rng.randint(5,event['tail']-1)
            if 0<dt<life:
                decay = 1-dt/life
                yield ('white' if i%4==0 else color),-.61,shard(a,.18+speed*dt*size,.34*decay*size,.024*decay,.004*dt*dt)
