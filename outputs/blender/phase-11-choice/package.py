"""Layout of three silent, frame-synchronous Blender studies."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import subprocess as sp,json
p=Path(__file__).resolve().parent
def font(f,n):return ImageFont.truetype('C:/Windows/Fonts/'+f+'.ttf',n)
title=font('arialbd',42)
body=font('arial',25)
mono=font('consolab',25)
tags=['Early','Tight','Late']
metadata=[json.loads((p/tag/'measure.json').read_bytes()) for tag in tags]
assert [m['decision']['route'] for m in metadata]==['evade','guard','late']
colors=['#68e7fd','#fed270','#ff9764']
def panel(n,slow):
    im=Image.new('RGB',(1680,864),'#081223')
    d=ImageDraw.Draw(im)
    d.text((24,24),'VOLT   /   SECOND WIND',font=mono,fill='#abc5d9')
    d.text((840,36),'RESPONSE STUDY    /    11.1',font=mono,anchor='mm',fill='#eef5ff')
    d.text((1654,36),('SLOW STUDY' if slow else 'REAL TIME')+f'    F{n:03}',font=mono,anchor='rm',fill='#95ddea')
    for i,(tag,m,label,c) in enumerate(zip(tags,metadata,['EVADE','GUARD','LATE'],colors)):
        x=20+550*i
        d.rectangle((x,76,x+539,198),fill='#12243a')
        d.rectangle((x,76,x+539,80),fill=c)
        d.text((x+19,94),label,font=title,fill=c)
        d.text((x+19,152),f"Read F{m['read_frame']}    /    Room {m['room']:.2f}",font=body,fill='#e6f0fc')
        with Image.open(p/tag/'render'/f'{n:04}.png') as pic:
            im.paste(pic.convert('RGB').crop((0,180,540,720)),(x,199))
        status='Tracking'
        if n>=m['read_frame']:status=['Lean away','Close guard','Too late'][i]
        if n>=72:status=['Clear   /   no pause','Blocked   /   1 repeat','Body hit   /   3 repeats'][i]
        d.text((x+17,751),status,font=body,fill=c)
        d.rectangle((x,816,x+539,820),fill='#254360')
        d.rectangle((x,816,x+round(539*(n-60)/35),820),fill=c)
        for k in (m['read_frame'],72):
            t=x+round(539*(k-60)/35)
            d.rectangle((t-2,809,t+2,827),fill='white')
    return im
dst=p/'Decision_Study.mp4'
if not dst.exists():
    with sp.Popen(['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s','1680x864','-r','60','-i','-','-an','-c:v','libx264','-threads','5','-preset','veryfast','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',dst],stdin=sp.PIPE) as enc:
        for slow in [False,True,False]:
            for n in range(60,96):
                pic=panel(n,slow)
                if slow and n==72:pic.save(p/'Decision.png')
                data=pic.tobytes()
                reps=8+(36 if n==72 else 24 if n==74 else 0) if slow else 1
                for _ in range(reps):enc.stdin.write(data)
    assert enc.returncode==0
info=json.loads(sp.check_output(['ffprobe','-v','error','-count_frames','-show_entries','stream=codec_name,width,height,nb_read_frames,avg_frame_rate,duration','-of','json',dst]))['streams']
assert len(info)==1 and int(info[0]['nb_read_frames'])==420 and float(info[0]['duration'])==7
(p/'Media.json').write_text(json.dumps(info,indent=2))
print(info)
