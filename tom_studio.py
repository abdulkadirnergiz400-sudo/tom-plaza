"""Offline storyboard preview renderer. No generative model or publishing."""
import hashlib,json,math,shutil,tempfile
import subprocess  # nosec B404 - local preview renderer
from pathlib import Path

def render_preview(plan, images, output, approved=False):
    if approved is not True: raise PermissionError('Render onayı gerekli')
    payload=dict(plan); ident=payload.pop('plan_id',None)
    if ident!=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest(): raise ValueError('Plan bütünlüğü')
    scenes=plan['storyboard']
    if not plan.get('reference') or not 1<=len(scenes)<=12 or len(images)!=len(scenes): raise ValueError('Referans ve sahne görselleri gerekli')
    durations=[]; end=0
    for s in scenes:
        d=s['end']-s['start']
        if not math.isfinite(d) or not 0<d<=30 or s['start']!=end: raise ValueError('Sahne süresi')
        end=s['end']; durations.append(d)
    if end>120 or end!=plan['duration']: raise ValueError('Toplam süre')
    output=Path(output).resolve()
    if output.suffix.lower()!='.mp4' or output.exists(): raise ValueError('Yeni MP4 yolu gerekli')
    ff=shutil.which('ffmpeg')
    if not ff: raise RuntimeError('FFmpeg gerekli')
    def run(args):
        subprocess.run([str(Path(ff).resolve()),'-nostdin','-v','error','-y',*args],check=True,timeout=120,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,shell=False)  # nosec B603 - fixed ffmpeg options and validated paths
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root=Path(tmp)
        for i,(src,d) in enumerate(zip(images,durations)):
            src=Path(src).resolve()
            if src.suffix.lower() not in ('.png','.jpg','.jpeg') or not src.is_file() or src.stat().st_size>20*1024*1024: raise ValueError('Yerel PNG/JPEG gerekli')
            run(['-protocol_whitelist','file,pipe','-f','image2','-loop','1','-framerate','24','-i',str(src),'-t',str(d),'-vf','scale=540:960:force_original_aspect_ratio=decrease,pad=540:960:(ow-iw)/2:(oh-ih)/2,setsar=1','-an','-c:v','libx264','-threads','2','-pix_fmt','yuv420p',str(root/f'{i}.mp4')])
        manifest=root/'list.txt'; manifest.write_text(''.join(f"file '{i}.mp4'\n" for i in range(len(scenes))),encoding='ascii')
        final=root/'preview.mp4'; run(['-protocol_whitelist','file','-f','concat','-safe','1','-i',str(manifest),'-c','copy',str(final)])
        with output.open('xb') as dst,final.open('rb') as src: shutil.copyfileobj(src,dst)
    return {'path':str(output),'plan_id':ident,'status':'preview_only','publish_allowed':False,'sha256':hashlib.sha256(output.read_bytes()).hexdigest()}
