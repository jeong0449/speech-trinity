"""English audio/transcript alignment using Wav2Vec2 and word edit distance."""
import argparse
import subprocess, tempfile
import hashlib
import json
import re
import time
import wave
from pathlib import Path

VERSION = '1.1'
MODEL = 'facebook/wav2vec2-base-960h'
CACHE_VERSION = 1



def read_scraps_html(path):
    """Extract spoken transcript paragraphs from a saved Scraps HTML page."""
    from html.parser import HTMLParser

    class ScrapsParser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.depth = 0
            self.found = False
            self.tag = None
            self.parts = []
            self.rows = []
            self.skip = 0

        def handle_starttag(self, tag, attrs):
            if not self.depth:
                if tag == 'div' and 'single-content' in dict(attrs).get('class', '').split():
                    self.depth = 1
                    self.found = True
                return
            if tag == 'div':
                self.depth += 1
            if tag in ('script', 'style'):
                self.skip += 1
            if self.skip:
                return
            if tag in ('p', 'h2', 'h3', 'h4'):
                self.finish()
                self.tag = tag
            elif tag == 'br' and self.tag:
                self.parts.append('\n')

        def handle_endtag(self, tag):
            if not self.depth:
                return
            if tag in ('script', 'style') and self.skip:
                self.skip -= 1
            if tag == self.tag:
                self.finish()
            if tag == 'div':
                self.depth -= 1
                if not self.depth:
                    self.finish()

        def handle_data(self, data):
            if self.depth and self.tag and not self.skip:
                self.parts.append(data)

        def finish(self):
            if self.tag:
                self.rows.append((self.tag, ''.join(self.parts).strip()))
            self.tag = None
            self.parts = []

    parser = ScrapsParser()
    parser.feed(path.read_text(encoding='utf-8-sig'))
    parser.close()
    if not parser.found:
        raise ValueError('Scraps HTML: single-content not found')
    rows = parser.rows
    start = next((i for i, (_, text) in enumerate(rows) if re.fullmatch(r'\*\s*\*\s*\*', text)), None)
    if start is None:
        raise ValueError('Scraps HTML: transcript separator not found')
    lines = []
    for tag, text in rows[start+1:]:
        if tag != 'p' or re.fullmatch(r'(?:.*\|\s*)?Transcript', text, re.I):
            continue
        if text.startswith('Note for Students & Writers:'):
            continue
        for line in text.splitlines():
            line = re.sub(r'\[[^\[\]]*\]', '', line)
            # Uppercase parenthetical cues; retain ordinary parenthetical speech.
            line = re.sub(r'\(([^()]*)\)', lambda m: '' if m[1].isupper() else m[0], line)
            line = re.sub(r'^\s*[A-Z][A-Z0-9 .’\'&/\-]{0,45}:\s*', '', line)
            line = ' '.join(line.split())
            # Preserve sung words, but not musical notation.
            line = line.replace('♪', '').strip()
            if re.search(r'[A-Za-z]', line):
                lines.append(line)
    if not lines:
        raise ValueError('Scraps HTML: no transcript lines found')
    return lines

def read_lines(path):
    if path.suffix.lower() in ('.html', '.htm'):
        return read_scraps_html(path)
    if path.suffix.lower() != '.pdf':
        return [x.strip() for x in path.read_text(encoding='utf-8-sig').splitlines() if x.strip()]
    from pypdf import PdfReader
    rows = []
    for n, page in enumerate(PdfReader(path).pages):
        raw = [x.strip() for x in (page.extract_text() or '').splitlines() if x.strip()]
        if n == 0 and raw and 'SCRIPTS.COM' in raw[0] and 'READING COPY' in raw:
            raw = raw[raw.index('READING COPY')+3:]
        for x in raw:
            if 'SCRIPTS.COM' in x or x.startswith('https://www.scripts.com/') or re.fullmatch(r'PAGE \d+/\d+', x):
                continue
            rows.append(x)
    joined = ' '.join(re.sub(r'^-\s+', '\n', x) for x in rows)
    return [x.strip() for x in re.split(r'\n|(?<=[.!?])\s+(?=[A-Z"\'])', joined) if x.strip()]


def tokens(text):
    return re.findall(r"[A-Z]+(?:'[A-Z]+)*", text.upper().replace('’', "'"))


def fingerprint(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def decode_frames(ids, times, vocab, blank):
    """Collapse consecutive CTC tokens, then split at word delimiters."""
    words, chars = [], []
    start = end = 0.0
    prev = None
    def flush():
        nonlocal chars
        word = ''.join(chars).strip("'")
        if word:
            words.append([word, max(0., start), end])
        chars = []
    for idx, t in zip(ids, times):
        idx, t = int(idx), float(t)
        if idx == prev:
            if chars and idx != blank and vocab.get(idx) != '|':
                end = t + .01
            continue
        prev = idx
        if idx == blank:
            continue
        c = vocab.get(idx, '')
        if c == '|':
            flush()
        elif re.fullmatch(r"[A-Z']", c):
            if not chars:
                start = t - .01
            chars.append(c)
            end = t + .01
        else:
            flush()
    flush()
    return words


def recognize(path, threads):
    import numpy as np
    import torch
    from transformers import AutoProcessor, AutoModelForCTC
    torch.set_num_threads(threads)
    with wave.open(str(path), 'rb') as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth(), f.getcomptype()) != (16000, 1, 2, 'NONE'):
            raise ValueError('Expected 16 kHz mono 16-bit PCM WAV')
        audio = np.frombuffer(f.readframes(f.getnframes()), dtype='<i2').astype(np.float32)/32768
    if len(audio) < 400:
        raise ValueError('Audio too short')
    print('Loading Wav2Vec2...', flush=True)
    processor = AutoProcessor.from_pretrained(MODEL)
    model = AutoModelForCTC.from_pretrained(MODEL).eval()
    vocab = {v:k for k,v in processor.tokenizer.get_vocab().items()}
    ids, times = [], []
    step, context = 320000, 32000
    begin = time.monotonic()
    with torch.inference_mode():
        for start in range(0, len(audio), step):
            end = min(start+step, len(audio))
            left, right = max(0,start-context), min(len(audio),end+context)
            chunk = audio[left:right]
            if len(chunk) < 400:
                break
            x = processor(chunk, sampling_rate=16000, return_tensors='pt').input_values
            logits = model(x).logits[0]
            centers = left + np.arange(len(logits))*320 + 200
            keep = (centers >= start) & (centers < end)
            ids.extend(logits.argmax(-1).cpu().numpy()[keep].tolist())
            times.extend((centers[keep]/16000).tolist())
            print(f'\rAcoustic analysis: {end/len(audio):6.1%}  {time.monotonic()-begin:.1f}s', end='', flush=True)
    print()
    return decode_frames(ids, times, vocab, model.config.pad_token_id)


def align(lines, words, min_coverage, fuzzy=.80, recover=True, indexed=False):
    from rapidfuzz.distance import Levenshtein
    ref, spans = [], []
    for line in lines:
        lo = len(ref)
        ref.extend(tokens(line))
        spans.append((lo, len(ref), line))
    hyp = [w[0] for w in words]
    mapping = {}
    for op in Levenshtein.opcodes(ref, hyp):
        if op.tag == 'equal':
            mapping.update(zip(range(op.src_start, op.src_end), range(op.dest_start, op.dest_end)))
    accepted, rejected, recovered = {}, {}, []
    for i, (lo, hi, line) in enumerate(spans):
        m = [mapping[j] for j in range(lo, hi) if j in mapping]
        cov = len(m)/max(1, hi-lo)
        reason = 'low word coverage' if not m or cov < min_coverage else ''
        if not reason and hi-lo <= 2 and cov < 1:
            reason = 'short ambiguous line'
        if not reason and words[m[-1]][2]-words[m[0]][1] > max(5., (hi-lo)*1.5+2):
            reason = 'excessive time span'
        if reason:
            rejected[i] = (cov, reason, line)
        else:
            accepted[i] = (m[0], m[-1], line)
    # Freeze baseline labels. Recover only within their unused word intervals.
    anchors = [(-1, -1, -1)] + [(i, x[0], x[1]) for i,x in sorted(accepted.items())] + [(len(lines), len(words), len(words))]
    if recover:
        for (li, _, left), (ri, right, _) in zip(anchors, anchors[1:]):
            if ri-li <= 1 or right-left <= 1:
                continue
            # Local monotone alignment with free gaps and weighted matches.
            refs = [(i, j) for i in range(li+1, ri) for j in range(spans[i][0], spans[i][1])]
            hs = hyp[left+1:right]
            n,m = len(refs),len(hs)
            if not n or not m or n*m > 2000000:
                continue
            import numpy as np
            trace = np.zeros((n+1,m+1), dtype=np.uint8)
            prev = np.zeros(m+1)
            for x, (_, j) in enumerate(refs, 1):
                cur = np.zeros(m+1)
                for y, h in enumerate(hs, 1):
                    r = ref[j]
                    sim = 1. if r == h else (Levenshtein.normalized_similarity(r,h) if min(len(r),len(h)) >= 4 else 0.)
                    best = prev[y]; move = 1
                    if cur[y-1] > best:
                        best,move = cur[y-1],2
                    if sim >= fuzzy and prev[y-1]+sim > best:
                        best,move = prev[y-1]+sim,3
                    cur[y]=best; trace[x,y]=move
                prev=cur
            pairs={}; x,y=n,m
            while x and y:
                move=trace[x,y]
                if move==3:
                    i,j=refs[x-1]; pairs.setdefault(i,[]).append((j,left+y)); x-=1; y-=1
                elif move==1: x-=1
                else: y-=1
            for i, pairs_i in sorted(pairs.items()):
                lo,hi,line=spans[i]; count=hi-lo
                hits=sorted(pairs_i); inds=[k for _,k in hits]
                exact=sum(ref[j]==hyp[k] for j,k in hits)
                cov=len(hits)/max(1,count)
                # Require stronger evidence for short lines; never invent a time.
                if count==1:
                    ok=exact==1 and n==1 and m==1
                elif count==2:
                    ok=len(hits)==2 and exact>=1
                else:
                    ok=len(hits)>=2 and cov>=max(.5,min_coverage) and (exact>=1 or len(hits)>=3)
                if not ok or words[inds[-1]][2]-words[inds[0]][1]>max(5.,count*1.5+2):
                    continue
                accepted[i]=(inds[0],inds[-1],line)
                recovered.append((i+1,cov,exact,words[inds[0]][1],words[inds[-1]][2],line))
                rejected.pop(i,None)
    labels=[(words[x][1],words[y][2],line) for _,(x,y,line) in sorted(accepted.items())]
    if indexed:
        return {i:(words[x][1],words[y][2],line) for i,(x,y,line) in accepted.items()}, rejected,len(mapping),len(ref),recovered
    return labels,list(rejected.values()),len(mapping),len(ref),recovered



def ctc_candidate(logp, target, blank):
    """Free-start/free-end CTC Viterbi; score each character by its peak posterior."""
    import numpy as np
    T,V=logp.shape
    if not target or T < len(target): return None
    states=np.full(2*len(target)+1,blank,dtype=int); states[1::2]=target
    S=len(states); prev=np.full(S,-np.inf); prev[0]=0
    trace=np.zeros((T,S),dtype=np.uint8)
    skip=np.zeros(S,dtype=bool); skip[3::2]=states[3::2]!=states[1:-2:2]
    best=-np.inf; finish=None
    # Compare against the blank path, allowing arbitrary leading/trailing audio.
    scores=logp-logp[:,blank,None]
    for t in range(T):
        one=np.r_[-np.inf,prev[:-1]]; two=np.r_[-np.inf,-np.inf,prev[:-2]]
        two[~skip]=-np.inf
        options=np.stack((prev,one,two)); move=options.argmax(axis=0)
        cur=options.max(axis=0)+scores[t,states]; cur[0]=0
        trace[t]=move
        if cur[-2]>best: best=float(cur[-2]); finish=t
        prev=cur
    if finish is None or not np.isfinite(best): return None
    state=S-2; peaks=np.full(len(target),-np.inf); frames=[]
    for t in range(finish,-1,-1):
        if state==0: break
        if state%2:
            j=state//2; peaks[j]=max(peaks[j],logp[t,states[state]]); frames.append(t)
        state-=int(trace[t,state])
    if state or not frames or not np.isfinite(peaks).all(): return None
    probs=np.exp(peaks)
    return min(frames),max(frames),float(np.exp(peaks.mean())),float((probs>=.15).mean())


def acoustic_recovery(audio_path, lines, accepted, rejected, args, key, analysis_path=None):
    import numpy as np
    cache=audio_path.with_name(audio_path.stem+'_ctc_local.npz')
    meta=json.dumps({'key':key,'algorithm':1},sort_keys=True)
    stored={}; dirty=False
    if cache.exists() and not args.refresh_cache:
        try:
            with np.load(cache,allow_pickle=False) as z:
                if str(z['meta'])==meta: stored={k:z[k] for k in z.files if k!='meta'}
        except (ValueError,OSError,KeyError): pass
    with wave.open(str(analysis_path or audio_path),'rb') as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth(),f.getcomptype())!=(16000,1,2,'NONE'):
            raise ValueError('Expected 16 kHz mono PCM WAV')
        audio=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(np.float32)/32768
    from transformers import AutoProcessor
    processor=AutoProcessor.from_pretrained(MODEL)
    vocab=processor.tokenizer.get_vocab(); blank=processor.tokenizer.pad_token_id
    anchors=[(-1,(0.,0.,''))]+sorted(accepted.items())+[(len(lines),(len(audio)/16000,len(audio)/16000,''))]
    gaps=[(li,ri,l[1],r[0]) for (li,l),(ri,r) in zip(anchors,anchors[1:]) if ri-li>1 and .15<=r[0]-l[1]<=args.max_local_seconds]
    model=None; recovered=[]; begin=time.monotonic()
    try:
        for k,(li,ri,left,right) in enumerate(gaps,1):
            lo=max(0,int(left*16000)); hi=min(len(audio),int(right*16000)); name=f'g{lo}_{hi}'
            if name not in stored:
                if model is None:
                    import torch
                    from transformers import AutoModelForCTC
                    torch.set_num_threads(args.threads); model=AutoModelForCTC.from_pretrained(MODEL).eval()
                a=max(0,lo-16000); b=min(len(audio),hi+16000)
                if b-a<400: continue
                with torch.inference_mode():
                    x=processor(audio[a:b],sampling_rate=16000,return_tensors='pt').input_values
                    lp=model(x).logits[0].log_softmax(-1).cpu().numpy()
                centers=a+np.arange(len(lp))*320+200
                keep=(centers>=lo)&(centers<hi)
                stored[name]=np.column_stack((centers[keep]/16000,lp[keep])).astype(np.float32); dirty=True
            data=stored[name]; candidates=[]
            for i in range(li+1,ri):
                text='|'.join(tokens(lines[i])); target=[vocab[c] for c in text if c in vocab]
                if len(target)<3 or len(target)!=len(text) or not len(data): continue
                hit=ctc_candidate(data[:,1:],target,blank)
                if hit is None: continue
                x,y,score,support=hit; start=max(left,float(data[x,0])-.01); end=min(right,float(data[y,0])+.01)
                if score<args.ctc_confidence or support<.8 or end-start>max(3.,len(tokens(lines[i]))*1.2+1) or end-start<.06: continue
                candidates.append((i,start,end,score,support))
            # Maximum-weight monotone nonoverlapping subset; never move anchors.
            dp=[]; back=[]
            for j,(i,start,end,score,support) in enumerate(candidates):
                weight=score*len(tokens(lines[i])); best=weight; parent=-1
                for h in range(j):
                    if candidates[h][2]<=start and dp[h]+weight>best: best=dp[h]+weight; parent=h
                dp.append(best); back.append(parent)
            if dp:
                j=max(range(len(dp)),key=dp.__getitem__)
                while j>=0:
                    i,start,end,score,support=candidates[j]; accepted[i]=(start,end,lines[i]); rejected.pop(i,None)
                    recovered.append((i+1,score,support,start,end,lines[i])); j=back[j]
            print(f'\rLocal CTC: {k}/{len(gaps)} | recovered {len(recovered)} | {time.monotonic()-begin:.1f}s',end='',flush=True)
    finally:
        if dirty:
            tmp=cache.with_name(cache.name+'.tmp')
            with tmp.open('wb') as f: np.savez_compressed(f,meta=np.array(meta),**stored)
            tmp.replace(cache)
        print()
    return sorted(recovered)


def interpolate(lines, accepted, rejected, duration, min_seconds=.25):
    """Allocate unused time proportionally to word count; no acoustic claim."""
    anchors=[(-1,(0.,0.,''))]+sorted(accepted.items())+[(len(lines),(duration,duration,''))]
    estimated=[]
    for (li,l),(ri,r) in zip(anchors,anchors[1:]):
        indices=[i for i in range(li+1,ri) if i in rejected]
        left=max(0.,l[1]); right=min(duration,r[0]); gap=right-left
        if not indices or gap < min_seconds*len(indices): continue
        weights=[max(1,len(tokens(lines[i]))) for i in indices]
        # Reserve a minimum readable duration, distribute remaining time by length.
        extra=gap-min_seconds*len(indices); total=sum(weights); start=left
        for j,(i,w) in enumerate(zip(indices,weights)):
            end=right if j==len(indices)-1 else start+min_seconds+extra*w/total
            accepted[i]=(start,end,'[EST] '+lines[i]); rejected.pop(i,None)
            estimated.append((i+1,start,end,lines[i])); start=end
    return estimated



def analysis_wav(source, folder):
    try:
        with wave.open(str(source),'rb') as f:
            if (f.getframerate(),f.getnchannels(),f.getsampwidth(),f.getcomptype())==(16000,1,2,'NONE'): return source
    except (wave.Error,EOFError): pass
    target=Path(folder)/'analysis.wav'
    print('Converting first audio track to 16 kHz mono...',flush=True)
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',str(source),'-map','0:a:0','-vn','-ar','16000','-ac','1','-c:a','pcm_s16le',str(target)],check=True)
    return target

def main():
    class HelpFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
        def _get_help_string(self, action):
            if action.default is None:
                return action.help
            return super()._get_help_string(action)

    p = argparse.ArgumentParser(
        description=f'Speech Trinity | Speech Aligner v{VERSION}\nAlign an English transcript to audio using Wav2Vec2 and word edit distance.',
        formatter_class=HelpFormatter,
        epilog='Examples:\n  python align_text.py dialogue.wav script.pdf\n  python align_text.py dialogue.wav script.txt -o labels.txt')
    p.add_argument('-v', '--version', action='version', version='%(prog)s v'+VERSION, help='Show program version and exit')
    p.add_argument('audio',type=Path,help='Audio or video file (FFmpeg for non-PCM input)')
    p.add_argument('script',type=Path,help='PDF, UTF-8 TXT or Scraps from the Loft HTML transcript')
    p.add_argument('-o','--output',type=Path,help='Output TSV label file (default: AUDIO_labels.txt)')
    p.add_argument('--min-coverage',type=float,default=.3,help='Baseline exact word match fraction per line')
    p.add_argument('--fuzzy',type=float,default=.80,help='Minimum local spelling similarity')
    p.add_argument('--no-recovery',action='store_true',help='Disable local recovery')
    p.add_argument('--no-ctc',action='store_true',help='Disable acoustic recovery')
    p.add_argument('--ctc-confidence',type=float,default=.45,help='Minimum geometric mean character peak posterior')
    p.add_argument('--max-local-seconds',type=float,default=20.,help='Maximum gap duration for local CTC')
    p.add_argument('--no-interpolation',action='store_true',help='Disable estimated labels')
    p.add_argument('--min-est-seconds',type=float,default=.25,help='Minimum seconds per estimated label')
    p.add_argument('--threads',type=int,default=4,help='PyTorch CPU threads')
    p.add_argument('--cache',type=Path,help='Recognition cache JSON path (default: AUDIO_ctc_words.json)')
    p.add_argument('--refresh-cache',action='store_true',help='Repeat acoustic analysis')
    p.add_argument('--extract-only',action='store_true',help='Extract cleaned transcript only')
    a=p.parse_args()
    if not .001 <= a.min_est_seconds <= 10 or not 0 < a.ctc_confidence <= 1 or not 0 < a.max_local_seconds <= 60 or not 0 < a.min_coverage <= 1 or a.threads < 1 or not .5 <= a.fuzzy <= 1:
        p.error('Invalid coverage or thread count')
    lines=read_lines(a.script)
    if not lines:
        p.error('No transcript text found')
    print(f'align_text.py v{VERSION} | {len(lines)} transcript lines',flush=True)
    if a.extract_only:
        out=a.output or a.script.with_name(a.script.stem+'_clean.txt')
        out.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        print(f'Saved: {out}')
        return
    from rapidfuzz.distance import Levenshtein
    begin=time.monotonic()
    out=a.output or a.audio.with_name(a.audio.stem+'_labels.txt')
    cache=a.cache or a.audio.with_name(a.audio.stem+'_ctc_words.json')
    rejected_path=out.with_name(out.stem+'_unmatched.txt')
    recognized_path=out.with_name(out.stem+'_recognized.txt')
    recovered_path=out.with_name(out.stem+'_recovered.txt')
    paths=[out,cache,rejected_path,recognized_path,recovered_path,a.audio,a.script]
    if len(set(x.resolve() for x in paths)) != len(paths):
        p.error('Input, output and cache paths must be distinct')
    with tempfile.TemporaryDirectory() as folder:
        analysis=analysis_wav(a.audio,folder)
        key={'version':CACHE_VERSION,'model':MODEL,'sha256':fingerprint(a.audio)}
        words=None
        if cache.exists() and not a.refresh_cache:
            try:
                data=json.loads(cache.read_text(encoding='utf-8'))
                if data['key']==key:
                    words=data['words']
                    print(f'Using cached recognition: {cache}')
            except (ValueError,KeyError,TypeError):
                pass
        if words is None:
            words=recognize(analysis,a.threads)
            tmp=cache.with_name(cache.name+'.tmp')
            tmp.write_text(json.dumps({'key':key,'words':words}),encoding='utf-8')
            tmp.replace(cache)
            print(f'Cache saved: {cache}')
        if not words:
            p.error('No recognized words')
        print(f'Recognized words: {len(words)}\nAligning word sequences...',flush=True)
        accepted,rejected,matches,total,recovered=align(lines,words,a.min_coverage,a.fuzzy,not a.no_recovery,indexed=True)
        baseline=len(accepted)-len(recovered)
        ctc=[]
        if not a.no_ctc and not a.no_recovery and rejected:
            ctc=acoustic_recovery(a.audio,lines,accepted,rejected,a,key,analysis)
        aligned_count=len(accepted)
        estimated=[]
        if not a.no_interpolation:
            with wave.open(str(analysis),'rb') as f:
                duration=f.getnframes()/f.getframerate()
            estimated=interpolate(lines,accepted,rejected,duration,a.min_est_seconds)
        est_path=out.with_name(out.stem+'_estimated.txt')
        with est_path.open('w',encoding='utf-8') as f:
            for i,start,end,line in estimated:
                f.write(f'{i}\t{start:.3f}\t{end:.3f}\t{line}\n')
        print(f'Aligned labels: {aligned_count} | Estimated: {len(estimated)} | Report: {est_path}')
        labels=[v for _,v in sorted(accepted.items())]; rejected=list(rejected.values())
        ctc_path=out.with_name(out.stem+'_ctc_recovered.txt')
        with ctc_path.open('w',encoding='utf-8') as f:
            for i,score,support,start,end,line in ctc:
                f.write(f'{i}\t{score:.3f}\t{support:.0%}\t{start:.3f}\t{end:.3f}\t{line}\n')
        print(f'CTC recovered: {len(ctc)} | Report: {ctc_path}')
        with recovered_path.open('w',encoding='utf-8') as f:
            for i,cov,exact,start,end,line in recovered:
                f.write(f'{i}\t{cov:.0%}\t{exact}\t{start:.3f}\t{end:.3f}\t{line}\n')
        print(f'Baseline labels: {baseline} | Recovered: {len(recovered)}')
        print(f'Recovery report: {recovered_path}')
        with out.open('w',encoding='utf-8') as f:
            for start,end,line in labels:
                f.write(f'{start:.3f}\t{end:.3f}\t{line.replace(chr(9)," ")}\n')
        with rejected_path.open('w',encoding='utf-8') as f:
            for coverage,reason,line in rejected:
                f.write(f'{coverage:.0%}\t{reason}\t{line}\n')
        with recognized_path.open('w',encoding='utf-8') as f:
            for word,start,end in words:
                f.write(f'{start:.3f}\t{end:.3f}\t{word}\n')
        print(f'Exact word matches: {matches}/{total} ({matches/max(1,total):.1%})')
        print(f'Labels: {len(labels)} | Unmatched lines: {len(rejected)}')
        print(f'Saved: {out}\nUnmatched: {rejected_path}\nRecognized: {recognized_path}')
        print(f'Elapsed: {time.monotonic()-begin:.1f}s')

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,RuntimeError,ImportError,subprocess.CalledProcessError) as e: raise SystemExit(f'Error: {e}')
