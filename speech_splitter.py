#!/usr/bin/env python3
"""Split audio near target durations at Silero VAD non-speech gaps."""
import argparse, hashlib, json, math, subprocess, tempfile, time, wave
from pathlib import Path
from importlib.metadata import version
VERSION = '1.1'


def file_hash(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''): h.update(block)
    return h.hexdigest()

def cache_path(path):
    return path.with_name(path.name+'.vad.json')

def load_vad(path):
    try:
        d=json.loads(path.read_text(encoding='utf-8'))
        n=d['samples']; ts=d['segments']
        if d['schema']!=1 or d['rate']!=16000 or not isinstance(n,int) or n<=0: return None
        end=0
        for x in ts:
            s,e=x['start'],x['end']
            if not isinstance(s,int) or not isinstance(e,int) or not end<=s<e<=n: return None
            end=e
        return d
    except (OSError,ValueError,KeyError,TypeError): return None

def save_vad(path,d):
    try:
        tmp=path.with_name(path.name+'.tmp'); tmp.write_text(json.dumps(d),encoding='utf-8'); tmp.replace(path)
        print('VAD cache saved:',path)
    except OSError as e: print('Warning: cache not saved:',e)

def options():
    class HelpFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
        def _get_help_string(self, action):
            if action.default is None:
                return action.help
            return super()._get_help_string(action)

    p = argparse.ArgumentParser(
        description=f'Speech Trinity | Speech Splitter v{VERSION}\nSplit audio at non-speech gaps and optionally render contextual subtitles in MP4.',
        formatter_class=HelpFormatter,
        epilog='Examples:\n  python speech_splitter.py dialogue.wav --labels labels.txt --format mp4\n  python speech_splitter.py dialogue.wav --labels labels.txt --format mp4 --portrait --context 1 --bitrate 64k')
    p.add_argument('-v', '--version', action='version', version='%(prog)s v'+VERSION, help='Show program version and exit')
    p.add_argument('input',type=Path,help='Audio or video file (first audio track)')
    for names,typ,default,helptext in [
        (('-m','--minutes'),float,15,'Target part length (minutes)'),
        (('--search',),float,60,'Initial search radius (seconds)'),
        (('--max-search',),float,180,'Expanded search radius (seconds)'),
        (('--min-silence',),int,200,'Minimum protected non-speech gap (ms)'),
        (('--min-tail',),float,5,'Minimum desired final part (minutes)'),
        (('-t','--threshold'),float,.5,'VAD threshold'),
        (('--min-speech',),int,100,'Minimum speech duration (ms)'),
        (('--pad',),int,50,'Speech protection padding (ms)'),
        (('--threads',),int,1,'CPU threads'),
        (('--fade',),int,20,'Edge fade (ms; zero disables)'),
        (('--bitrate',),str,'128k','MP3/AAC audio bitrate')]:
        p.add_argument(*names,type=typ,default=default,help=helptext)
    for flag,helptext in [('hard-cut','Allow cutting speech if no safe cut exists'),('refresh-cache','Recompute VAD'),('dry-run','Plan only; cache may be written'),('verbose','Show cut and label details')]:
        p.add_argument('--'+flag,action='store_true',help=helptext)
    p.add_argument('-f','--force',action='store_true',help='Overwrite outputs')
    p.add_argument('--format',choices=['wav','mp3','flac','mp4'],default='wav',help='Output media format')
    p.add_argument('--portrait',action='store_true',help='Vertical 720x1280 MP4 (default 1280x720)')
    p.add_argument('--font-size',type=int,default=42,help='MP4 subtitle font size in pixels')
    p.add_argument('--context',type=int,choices=[0,1,2],default=1,help='Number of previous and next captions to show')
    p.add_argument('--hide-est',action='store_true',help='Omit estimated subtitles from MP4 only')
    p.add_argument('--labels',type=Path,help='Audacity TSV labels')
    p.add_argument('-o','--output-dir',type=Path,help='Output directory (default: INPUT_split)')
    p.add_argument('--prefix',help='Output filename prefix (default: input stem)')
    p.add_argument('--vad-cache',type=Path,help='Explicit shared VAD cache')
    p.add_argument('--own-vad',action='store_true',help='Ignore mapped Trimmer cache and use splitter VAD settings')
    p.add_argument('--no-trim-intro',action='store_true',help='Keep audio before first aligned label')
    p.add_argument('--no-trim-outro',action='store_true',help='Keep audio after last aligned label')
    p.add_argument('--edge-pad',type=float,default=1.0,help='Seconds to retain before and after aligned dialogue')
    a=p.parse_args()
    if not math.isfinite(a.edge_pad) or a.edge_pad<0: p.error('--edge-pad must be finite and nonnegative')
    if not all(math.isfinite(x) for x in [a.minutes,a.search,a.max_search,a.min_tail,a.threshold]) or not (a.minutes>0 and 0<=a.search<=a.max_search and a.min_tail>=0 and 0<a.threshold<1 and min(a.min_speech,a.min_silence,a.threads)>0 and min(a.pad,a.fade)>=0): p.error('Invalid numeric settings')
    if a.min_tail>=a.minutes: p.error('--min-tail must be smaller than --minutes')
    if a.format=='mp4' and not a.labels: p.error('MP4 requires --labels')
    if not 12<=a.font_size<=100: p.error('--font-size must be 12–100')
    if not a.input.is_file(): p.error('Input not found')
    if a.prefix and (Path(a.prefix).name!=a.prefix or a.prefix in ('.','..')): p.error('Invalid prefix')
    return a

def run(cmd):
    subprocess.run(list(map(str,cmd)),check=True)

def detect(a):
    source=a.input
    digest=file_hash(source)
    settings=dict(model=version('silero-vad'),threshold=a.threshold,min_speech=a.min_speech,min_silence=50,pad=a.pad)
    cache=a.vad_cache or (source.with_name(source.name+'.split_vad.json') if a.own_vad else cache_path(source))
    if not a.refresh_cache:
        d=load_vad(cache)
        if not a.vad_cache and not a.own_vad and (not d or d.get('sha256')!=digest or (d.get('kind')!='mapped' and d.get('settings')!=settings)):
            alternate=source.with_name(source.name+'.split_vad.json')
            other=load_vad(alternate)
            if other and other.get('sha256')==digest and other.get('settings')==settings: cache,d=alternate,other
        if d and d.get('sha256')==digest and ((d.get('kind')=='mapped' and not a.own_vad) or (d.get('kind')=='detected' and d.get('settings')==settings)):
            print('Using VAD cache:',cache,'|',d['kind'],'|',d['settings'])
            return d['samples']/16000,[(x['start']/16000,x['end']/16000) for x in d['segments']]
        if a.vad_cache: raise ValueError('Explicit VAD cache does not match input/settings')
    import torch
    from silero_vad import load_silero_vad,get_speech_timestamps
    with tempfile.TemporaryDirectory() as d:
        wav=Path(d)/'analysis.wav'
        print('Preparing 16 kHz mono analysis audio...')
        run(['ffmpeg','-nostdin','-v','error','-y','-i',source,'-map','0:a:0','-vn','-ar','16000','-ac','1','-c:a','pcm_s16le',wav])
        with wave.open(str(wav),'rb') as f:
            duration=f.getnframes()/16000; raw=bytearray(f.readframes(f.getnframes()))
    if not raw: raise ValueError('Empty audio')
    audio=torch.frombuffer(raw,dtype=torch.int16).float()/32768
    torch.set_num_threads(a.threads)
    print('Loading Silero VAD',settings['model']); model=load_silero_vad()
    start=time.monotonic(); last=-1
    def progress(p):
        nonlocal last
        n=min(100,int(p))
        if n!=last:
            last=n; print(f"\r[{'#'*(n*30//100):30s}] {n:3d}% {time.monotonic()-start:.1f}s",end='',flush=True)
    print('Detecting speech...')
    ts=get_speech_timestamps(audio,model,sampling_rate=16000,threshold=a.threshold,min_speech_duration_ms=a.min_speech,min_silence_duration_ms=50,speech_pad_ms=a.pad,return_seconds=False,progress_tracking_callback=progress)
    progress(100); print()
    speech=[(x['start']/16000,x['end']/16000) for x in ts]
    # Keep mapped cache intact when requesting independent detection.
    dest=source.with_name(source.name+'.split_vad.json') if a.own_vad or a.refresh_cache or cache_path(source).exists() else cache_path(source)
    save_vad(dest,dict(schema=1,rate=16000,sha256=digest,samples=len(audio),settings=settings,kind='detected',segments=ts))
    return duration,speech

def read_labels(path):
    rows=[]
    if path:
        for n,line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
            if not line.strip(): continue
            s,e,t=line.split('\t',2); s,e=float(s),float(e)
            if not(math.isfinite(s) and math.isfinite(e) and 0<=s<=e): raise ValueError(f'Invalid label at line {n}')
            rows.append((s,e,t))
    return rows

def trim_bounds(duration,labels,a):
    if not a.labels or (a.no_trim_intro and a.no_trim_outro):
        return 0.,duration,[]
    aligned=[(s,e) for s,e,t in labels if not t.lstrip().startswith('[EST]') and t.strip()]
    if not aligned or any(not 0<=s<e<=duration+0.001 for s,e in aligned):
        return 0.,duration,['Warning: no usable aligned label range; edge trimming skipped.']
    lo=0. if a.no_trim_intro else max(0.,min(s for s,e in aligned)-a.edge_pad)
    hi=duration if a.no_trim_outro else min(duration,max(e for s,e in aligned)+a.edge_pad)
    if not 0<=lo<hi<=duration:
        return 0.,duration,['Warning: invalid trim range; edge trimming skipped.']
    return lo,hi,[]


def plan(duration,speech,labels,a,start=0.,stop=None):
    duration=duration if stop is None else stop
    speech=[(max(start,s),min(duration,e)) for s,e in speech if s<duration and e>start]
    gaps=[]; end=start
    for s,e in sorted(speech)+[(duration,duration)]:
        if s-end>=a.min_silence/1000: gaps.append((end,s))
        end=max(end,e)
    cuts=[start]; details=[]; length=a.minutes*60; tail=a.min_tail*60
    while duration-cuts[-1]>length:
        target=cuts[-1]+length
        if duration-target<tail: break
        candidates=[]
        for radius in sorted(set([a.search,a.max_search])):
            for s,e in gaps:
                margin=min(.05,(e-s)/4)
                lo=max(s+margin,target-radius,cuts[-1]+min(1,length/2)); hi=min(e-margin,target+radius,duration-tail)
                if lo>hi or hi>=duration: continue
                c=max(lo,min(hi,(s+e)/2))
                crossing=sum(x<c<y for x,y,t in labels if not t.lstrip().startswith('[EST]'))
                candidates.append((crossing,abs(c-target),-(e-s),c))
            if candidates: break
        if candidates:
            _,_,g,c=min(candidates); details.append((c,-g,'VAD'))
        elif a.hard_cut:
            c=target; details.append((c,0,'HARD CUT'))
        else:
            later=[((s+e)/2,e-s) for s,e in gaps if target+a.max_search<(s+e)/2<=duration-tail and (s+e)/2<duration]
            if not later:
                print('Warning: no safe cut; keeping remaining audio together.'); break
            c,g=min(later); details.append((c,g,'EXTENDED'))
        cuts.append(c)
    return cuts+[duration],details

def label_parts(labels,cuts,original_duration=None):
    parts=[[] for _ in cuts[1:]]; warnings=[]
    for s,e,t in labels:
        hits=0
        for i,(lo,hi) in enumerate(zip(cuts,cuts[1:])):
            if s==e:
                if not(lo<=s<hi or (i==len(parts)-1 and s==hi)): continue
            elif max(s,lo)>=min(e,hi): continue
            parts[i].append((max(s,lo)-lo,min(e,hi)-lo,t)); hits+=1
        trimmed=(cuts[0]>0 and s<cuts[0]) or (original_duration is not None and cuts[-1]<original_duration and e>cuts[-1])
        if trimmed:
            warnings.append(f'Edge trim: label {"removed" if hits==0 else "clipped"}: {s:.3f}-{e:.3f} {t}')
        elif hits!=1: warnings.append(f'Label {"duplicated" if hits>1 else "outside audio"}: {s:.3f}-{e:.3f} {t}')
    return parts,warnings

def stamp(t):
    h,r=divmod(round(t*1000),3600000); m,r=divmod(r,60000); s,ms=divmod(r,1000)
    return f'{h:02d}:{m:02d}:{s:02d}.{ms:03d}'

def ass_time(t):
    h,r=divmod(max(0,round(t*100)),360000); m,r=divmod(r,6000); sec,cs=divmod(r,100)
    return f'{h}:{m:02d}:{sec:02d}.{cs:02d}'


def write_ass(path, rows, a, duration):
    w,h=(720,1280) if a.portrait else (1280,720)
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Arial,{a.font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,40,40,40,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    import textwrap
    visible=[(s,e,t) for s,e,t in sorted(rows) if s<duration and not (a.hide_est and t.lstrip().startswith('[EST]'))]
    # Same-start labels are grouped so none is silently lost.
    groups=[]
    for s,e,t in visible:
        tick=round(s*100)
        if groups and groups[-1][0]==tick: groups[-1][1].append(t)
        else: groups.append((tick,[t]))
    events=[]
    for i,(tick,_) in enumerate(groups):
        start=tick/100; end=groups[i+1][0]/100 if i+1<len(groups) else duration
        if round(end*100)<=tick: continue
        for offset in range(-a.context,a.context+1):
            j=i+offset
            if not 0<=j<len(groups): continue
            texts=groups[j][1]; est=all(t.lstrip().startswith('[EST]') for t in texts)
            color='80D8FF' if est and offset==0 else ('FFFFFF' if offset==0 else '888888')
            size=a.font_size if offset==0 else max(12,round(a.font_size*.72))
            slot=h/(2*a.context+1) if a.context else h
            y=round(h/2+offset*slot)
            # Conservative wrapping and shrinking within each fixed-height slot.
            raw=' / '.join(texts).replace(chr(92),'／').replace('{','｛').replace('}','｝').replace('\t',' ')
            while True:
                lines=textwrap.wrap(raw,width=max(8,int((w-100)/(size*.65))),break_long_words=True) or ['']
                if len(lines)*size*1.35<=slot*.85 or size<=8: break
                size-=1
            text=r'\N'.join(lines)
            tags=r'{\an5\pos('+str(w//2)+','+str(y)+r')\fs'+str(size)+r'\c&H'+color+r'&}'
            events.append(f'Dialogue: 0,{ass_time(start)},{ass_time(end)},Main,,0,0,0,,{tags}{text}')
    path.write_text(header+'\n'.join(events)+'\n',encoding='utf-8')


def export_video(path, source, lo, length, rows, a):
    w,h=(720,1280) if a.portrait else (1280,720)
    fade=min(a.fade/1000,length/2)
    with tempfile.TemporaryDirectory() as tmp:
        write_ass(Path(tmp)/'captions.ass',rows,a,length)
        cmd=['ffmpeg','-nostdin','-v','error','-y' if a.force else '-n',
             '-f','lavfi','-i',f'color=c=black:s={w}x{h}:r=10',
             '-ss',f'{lo:.9f}','-i',str(source),'-map','0:v:0','-map','1:a:0',
             '-vf','ass=captions.ass','-t',f'{length:.9f}']
        if fade: cmd+=['-af',f'afade=t=in:st=0:d={fade:.9f},afade=t=out:st={length-fade:.9f}:d={fade:.9f}']
        cmd+=['-c:v','libx264','-preset','fast','-crf','28','-pix_fmt','yuv420p',
              '-c:a','aac','-b:a',a.bitrate,'-movflags','+faststart',str(path.resolve())]
        subprocess.run(cmd,cwd=tmp,check=True)


def main():
    a=options(); start=time.monotonic(); a.input=a.input.resolve()
    print(f'speech_splitter.py v{VERSION}\nInput: {a.input}')
    labels=read_labels(a.labels); duration,speech=detect(a)
    print(f'Duration: {duration/60:.2f} min | Speech segments: {len(speech)}')
    lo,hi,trim_warnings=trim_bounds(duration,labels,a)
    trim_report=[f'Intro removed: {stamp(lo)}',f'Outro removed: {stamp(duration-hi)}',
                 f'Edge padding: {a.edge_pad:g} sec',f'Total removed: {lo+duration-hi:.2f} sec',
                 f'Effective duration: {(hi-lo)/60:.2f} min']
    if a.labels:
        print('Automatic edge trimming:')
        for line in trim_report+trim_warnings: print('  '+line)
    cuts,details=plan(duration,speech,labels,a,lo,hi); parts,warnings=label_parts(labels,cuts,duration)
    edge_warnings=[w for w in warnings if w.startswith('Edge trim:')]
    if edge_warnings: print(f'Warning: {len(edge_warnings)} labels removed or clipped by edge trimming; use --verbose for details.')
    report=[f'Version: {VERSION}',f'Options: {vars(a)}',f'Duration: {duration:.6f}s',f'Speech segments: {len(speech)}']
    report+=trim_report+trim_warnings
    for i,(lo,hi) in enumerate(zip(cuts,cuts[1:]),1):
        line=f'Part {i:02d}: {stamp(lo)} - {stamp(hi)} ({(hi-lo)/60:.2f} min)'; print(line); report.append(line)
    for c,g,k in details:
        line=f'Cut {stamp(c)} | gap {g:.3f}s | {k}'; report.append(line)
        if a.verbose or k!='VAD': print(line)
    report+=warnings
    if warnings: print(f'Label warnings: {len(warnings)}')
    if a.verbose:
        for w in warnings: print(w)
    if a.dry_run: print('Dry run: no audio or labels exported.'); return
    out=a.output_dir or a.input.with_name(a.input.stem+'_split'); prefix=a.prefix or a.input.stem
    paths=[out/f'{prefix}_{i:02d}.{a.format}' for i in range(1,len(cuts))]
    lp=[p.with_name(p.stem+'_labels.txt') for p in paths] if a.labels else []
    rp=out/'split_report.txt'; protected={a.input}
    if a.labels: protected.add(a.labels.resolve())
    for p in paths+lp+[rp]:
        if p.resolve() in protected: raise ValueError(f'Output would overwrite input: {p}')
        if p.exists() and not a.force: raise FileExistsError(f'{p} exists; use --force')
    out.mkdir(parents=True,exist_ok=True)
    codec={'wav':['-c:a','pcm_s16le'],'flac':['-c:a','flac'],'mp3':['-c:a','libmp3lame','-b:a',a.bitrate],'mp4':[]}[a.format]
    for i,(lo,hi) in enumerate(zip(cuts,cuts[1:])):
        length=hi-lo; fade=min(a.fade/1000,length/2)
        cmd=['ffmpeg','-nostdin','-v','error','-y' if a.force else '-n','-ss',f'{lo:.9f}','-i',a.input,'-map','0:a:0','-vn','-t',f'{length:.9f}']
        if fade: cmd+=['-af',f'afade=t=in:st=0:d={fade:.9f},afade=t=out:st={length-fade:.9f}:d={fade:.9f}']
        print(f'Exporting [{i+1}/{len(paths)}] {paths[i].name}',flush=True)
        if a.format=='mp4': export_video(paths[i],a.input,lo,length,parts[i],a)
        else: run(cmd+codec+[paths[i]])
        if a.labels: lp[i].write_text(''.join(f'{s:.6f}\t{e:.6f}\t{t}\n' for s,e,t in parts[i]),encoding='utf-8')

    report.append(f'Elapsed: {time.monotonic()-start:.1f}s'); rp.write_text('\n'.join(report)+'\n',encoding='utf-8')
    print(f'Saved: {out}\nFiles: {len(paths)} | Elapsed: {time.monotonic()-start:.1f}s')

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,RuntimeError,ImportError,subprocess.CalledProcessError) as e: raise SystemExit(f'Error: {e}')
