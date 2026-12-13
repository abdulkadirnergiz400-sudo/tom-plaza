"""Offline technical video analysis, not semantic interpretation."""
import hashlib, math, shutil, tempfile, json
import subprocess  # nosec B404 - local media analysis
from pathlib import Path

def inspect(social, project, ident, output):
    data=social.get(project,ident)
    p=(social.archive/data['file']).resolve()
    if p.parent!=social.archive or not p.is_file() or p.stat().st_size>250*1024**2 or hashlib.sha256(p.read_bytes()).hexdigest()!=ident:
        raise ValueError('Referans bütünlüğü bozuk')
    duration=float(data['duration'])
    if not math.isfinite(duration) or not 0<duration<=600: raise ValueError('Süre')
    ff=shutil.which('ffmpeg')
    if not ff: raise RuntimeError('FFmpeg gerekli')
    root=Path(output).resolve(); root.mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix='vision-',dir=root))
    def run(args):
        return subprocess.run([str(Path(ff).resolve()),'-nostdin','-v','error','-protocol_whitelist','file','-threads','1','-i',str(p),*args],capture_output=True,check=True,timeout=120,shell=False).stdout  # nosec B603 - fixed ffmpeg arguments and verified archive file
    # Uniform grayscale samples, bounded to 600 frames; differences are only cut candidates.
    raw=run(['-an','-vf','fps=1,scale=64:64,format=gray','-frames:v','600','-f','rawvideo','-'])
    frames=[raw[i:i+4096] for i in range(0,len(raw),4096) if len(raw[i:i+4096])==4096]
    cuts=[{'approx_second':i,'difference':round(d,3)} for i in range(1,len(frames)) if (d:=sum(abs(a-b) for a,b in zip(frames[i-1],frames[i]))/(4096*255))>=.22]
    times=sorted(set(round(duration*i/ min(12,max(1,math.ceil(duration))),3) for i in range(min(12,max(1,math.ceil(duration))))))
    samples=[]
    for i,t in enumerate(times):
        name=f'frame_{i:02}.jpg'
        run(['-ss',str(t),'-an','-frames:v','1','-vf','scale=480:480:force_original_aspect_ratio=decrease','-y',str(folder/name)])
        if (folder/name).is_file(): samples.append({'second':t,'file':name})
    result={'reference':ident,'duration':duration,'samples':samples,'cut_candidates':cuts,'semantic_status':'not_analyzed','transcript_status':'not_analyzed','publish_allowed':False}
    (folder/'analysis.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return folder,result
