"""Frame-aligned return study, Blender plates and silent H.264 output."""
import subprocess as sp,json
from pathlib import Path
from PIL import Image,ImageFont,ImageDraw
p=Path(__file__).resolve().parent
title=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf',38)
mono=ImageFont.truetype('C:/Windows/Fonts/consolab.ttf',23)
out=p/'v2/Counter_Study.mp4'
def plate(n,slow):
    a=Image.new('RGB',(1680,816),'#081323')
    d=ImageDraw.Draw(a)
    d.text((20,20),'VOLT   /   SECOND WIND      +      11.2    COUNTER TIMING',fill='#c0d7ec',font=mono)
    d.text((1658,20),('SLOW STUDY' if slow else 'REAL TIME')+f'    F{n:03}',anchor='ra',fill='#c0d7ec',font=mono)
    for i,(tag,name,k,c) in enumerate([('Early','EVADE',79,'#65e2ff'),('Tight','GUARD',82,'#ffcd62'),('Late','LATE',None,'#ff9364')]):
        x=20+550*i
        d.rectangle((x,68,x+539,150),fill='#14263c')
        d.rectangle((x,68,x+539,72),fill=c)
        d.text((x+16,90),name,font=title,fill=c)
        d.text((x+521,103),f'RETURN  F{k}' if k else 'NO RETURN',anchor='ra',font=mono,fill='white')
        base=p/'v2' if k else p.parent/'phase-11-choice'
        with Image.open(base/tag/'render'/f'{n:04}.png') as im:
            a.paste(im.crop((0,180,540,720)),(x,151))
        label='Approach' if n<72 else ['Slip','Block','Body contact'][i]
        if k and n>=k-4:label='Counter' if n<k else 'Contact' if n<=k+1 else 'Recovery'
        if not k and n>=76:label='Recovery'
        d.text((x+12,715),label,font=mono,fill=c)
        d.rectangle((x,770,x+539,774),fill='#22354c')
        d.rectangle((x,770,x+round((n-60)*539/35),774),fill=c)
        for f in [72]+([k] if k else []):
            u=x+round((f-60)*539/35)
            d.rectangle((u-2,764,u+2,780),fill='white')
    return a
with sp.Popen(['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s','1680x816','-r','60','-i','-','-an','-c:v','libx264','-threads','5','-preset','veryfast','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',out],stdin=sp.PIPE) as enc:
    for slow in [False,True,False]:
        for n in range(60,96):
            pic=plate(n,slow)
            if slow and n==79:pic.save(p/'v2/Counter.png')
            buf=pic.tobytes()
            for _ in range((8+20*(n in [72,79,82])) if slow else 1):enc.stdin.write(buf)
assert enc.returncode==0
info=json.loads(sp.check_output(['ffprobe','-v','error','-count_frames','-show_entries','stream=codec_name,width,height,nb_read_frames,avg_frame_rate,duration','-of','json',out]))['streams']
assert len(info)==1 and int(info[0]['nb_read_frames'])==420 and float(info[0]['duration'])==7
(p/'v2/Media.json').write_text(json.dumps(info,indent=2))
print(info)
