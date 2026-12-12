#!/usr/bin/env python3
"""Speech Trinity: detect speech and shorten non-speech intervals."""
import argparse
import hashlib, json, subprocess, tempfile
import sys
import time
import wave
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError

VERSION = '1.1'
SAMPLE_RATE = 16000
PRESETS = {'light': (-15,2,10,150,3), 'normal': (-20,3,10,150,6), 'strong': (-25,5,5,200,9)}

def compress_pcm(data, preset):
    threshold, ratio, attack, release, gain = PRESETS[preset]
    filters = (f'acompressor=threshold={10**(threshold/20):.9f}:ratio={ratio}:'
               f'attack={attack}:release={release}:makeup={10**(gain/20):.9f},'
               f'alimiter=limit={10**(-1/20):.9f}:level=false:latency=true')
    cmd = ['ffmpeg','-nostdin','-v','error','-f','s16le','-ar','16000','-ac','1','-i','pipe:0',
           '-af',filters,'-f','s16le','-c:a','pcm_s16le','pipe:1']
    out = subprocess.run(cmd,input=data,stdout=subprocess.PIPE,check=True).stdout
    if len(out) != len(data):
        raise RuntimeError('Compression changed sample count; output not written.')
    return out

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
    parser = argparse.ArgumentParser(
        description=f'Speech Trinity | Speech Trimmer v{VERSION}\nDetect speech with Silero VAD and shorten non-speech intervals.',
        formatter_class=HelpFormatter,
        epilog='Examples:\n  python dialogue_extract.py movie.mkv\n  python dialogue_extract.py movie.mkv -o dialogue.wav -t 0.6 --min-silence 300 --pad 100 --max-gap 400\n  python dialogue_extract.py movie.mkv -o compressed.wav --compress strong')
    parser.add_argument('-v', '--version', action='version', version='%(prog)s v'+VERSION, help='Show program version and exit')
    parser.add_argument('input', type=Path, help='Audio or video file (FFmpeg for non-PCM input)')
    parser.add_argument('-o', '--output', type=Path, help='Output WAV path (default: INPUT_dialogue.wav)')
    parser.add_argument('-t', '--threshold', type=float, default=0.5, help='Speech probability threshold')
    parser.add_argument('--min-speech', type=int, default=150, help='Minimum speech duration (ms)')
    parser.add_argument('--min-silence', type=int, default=500, help='Minimum silence duration (ms)')
    parser.add_argument('--pad', type=int, default=200, help='Padding before and after speech (ms)')
    parser.add_argument('--max-gap', type=int, default=800, help='Maximum retained gap between segments (ms)')
    parser.add_argument('--gap-mode', choices=['ambient', 'silence'], default='ambient', help='Retain original background or insert digital silence')
    parser.add_argument('--crossfade', type=int, default=20, help='Crossfade at ambient cuts (ms; 0 disables)')
    parser.add_argument('-f', '--force', action='store_true', help='Overwrite existing output')
    parser.add_argument('--refresh-cache', action='store_true', help='Repeat VAD detection')
    parser.add_argument('--compress', nargs='?', const='normal', choices=PRESETS, help='Compress edited audio using FFmpeg; without a preset uses normal; omitted means off')
    args = parser.parse_args()
    if not 0 < args.threshold < 1:
        parser.error('Threshold must be between 0 and 1 (exclusive).')
    if min(args.min_speech, args.min_silence, args.pad, args.max_gap, args.crossfade) < 0:
        parser.error('Durations must be non-negative.')
    source = args.input
    target = args.output or source.with_name(source.stem + '_dialogue.wav')
    if source.resolve() == target.resolve():
        parser.error('Input and output must be different files.')
    if target.exists() and not args.force:
        parser.error('Output exists. Choose another name or use --force.')
    if target.suffix.lower() != '.wav':
        parser.error('Output must have a .wav extension.')
    started = time.perf_counter()
    try:
        import torch
        from silero_vad import load_silero_vad, get_speech_timestamps
    except ImportError as exc:
        parser.exit(1, f'Dependency error: {exc}\nInstall with: python -m pip install silero-vad\n')
    try:
        vad_version = version('silero-vad')
    except PackageNotFoundError:
        vad_version = 'unknown'
    print(f'dialogue_extract.py v{VERSION} | Silero VAD {vad_version}')
    print(f'Input: {source}\nOutput: {target}')
    print(f'Threshold: {args.threshold}; min speech: {args.min_speech} ms; '
          f'min silence: {args.min_silence} ms; pad: {args.pad} ms; max gap: {args.max_gap} ms')
    print(f'Gap mode: {args.gap_mode}; crossfade: {args.crossfade} ms')
    print(f'Compression: {args.compress or "off"}')
    torch.set_num_threads(1)
    print('Reading audio...', flush=True)
    with tempfile.TemporaryDirectory() as folder:
        with wave.open(str(analysis_wav(source,folder)), 'rb') as f:
            raw = bytearray(f.readframes(f.getnframes()))
    if not raw:
        parser.error('Input audio is empty.')
    wav = torch.frombuffer(raw, dtype=torch.int16).float() / 32768.0
    settings=dict(model=vad_version,threshold=args.threshold,min_speech=args.min_speech,min_silence=args.min_silence,pad=args.pad)
    digest=file_hash(source)
    cached=None if args.refresh_cache else load_vad(cache_path(source))
    if cached and cached.get('sha256')==digest and cached.get('settings')==settings and cached.get('kind')=='detected' and cached['samples']==len(wav):
        timestamps=cached['segments']; print('Using VAD cache:',cache_path(source))
    else:
        print('Loading Silero VAD model...', flush=True)
        model = load_silero_vad()
        print('Detecting speech...', flush=True)
        last_percent = -1
        detect_start = time.perf_counter()
        def progress(value):
            nonlocal last_percent
            percent = max(0, min(100, int(value)))
            if percent != last_percent:
                filled = percent * 30 // 100
                elapsed = time.perf_counter() - detect_start
                print(f'\r[{"#" * filled}{"-" * (30-filled)}] {percent:3d}%  {elapsed:.1f}s', end='', flush=True)
                last_percent = percent
        progress(0)
        timestamps = get_speech_timestamps(
            wav, model, sampling_rate=SAMPLE_RATE, threshold=args.threshold,
            min_speech_duration_ms=args.min_speech,
            min_silence_duration_ms=args.min_silence, speech_pad_ms=args.pad,
            return_seconds=False, progress_tracking_callback=progress)
        progress(100)
        print()
        save_vad(cache_path(source),dict(schema=1,rate=16000,sha256=digest,samples=len(wav),settings=settings,kind='detected',segments=timestamps))
    if not timestamps:
        print('No speech detected. No output written.')
        return 1
    print(f'Detected segments: {len(timestamps)}')
    print('Editing audio...', flush=True)
    chunks = []
    previous_end = None
    max_gap = SAMPLE_RATE * args.max_gap // 1000
    fade_samples = SAMPLE_RATE * args.crossfade // 1000
    output_timestamps=[]
    position=0
    for segment in timestamps:
        start, end = segment['start'], segment['end']
        if previous_end is not None:
            gap = max(0, start - previous_end)
            if gap <= max_gap:
                chunks.append(wav[previous_end:start])
            elif args.gap_mode == 'silence':
                chunks.append(wav.new_zeros(max_gap))
            else:
                overlap = min(fade_samples, max_gap // 2, gap - max_gap)
                left_n = (max_gap + overlap) // 2
                right_n = max_gap + overlap - left_n
                left = wav[previous_end:previous_end + left_n]
                right = wav[start - right_n:start]
                if overlap:
                    weight = torch.linspace(0, 1, overlap, dtype=wav.dtype)
                    mixed = left[-overlap:] * (1 - weight) + right[:overlap] * weight
                    chunks.extend((left[:-overlap], mixed, right[overlap:]))
                else:
                    chunks.extend((left, right))
        if previous_end is not None: position += min(gap,max_gap)
        output_timestamps.append(dict(start=position,end=position+end-start))
        position += end-start
        chunks.append(wav[start:end])
        previous_end = end
    result = torch.cat(chunks)
    pcm = (result * 32768.0).round().clamp(-32768, 32767).to(torch.int16)
    data = pcm.numpy().tobytes()
    if args.compress:
        print(f'Compressing audio ({args.compress})...', flush=True)
        data = compress_pcm(data, args.compress)
    assert position==len(result)
    print('Saving audio...', flush=True)
    with target.open('wb' if args.force else 'xb') as stream:
        with wave.open(stream, 'wb') as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(SAMPLE_RATE)
            f.writeframes(data)
    save_vad(cache_path(target),dict(schema=1,rate=16000,sha256=file_hash(target),samples=len(result),settings=settings,kind='mapped',segments=output_timestamps))
    original_min = len(wav) / SAMPLE_RATE / 60
    result_min = len(result) / SAMPLE_RATE / 60
    print(f'Original:  {original_min:.1f} min')
    print(f'Edited:    {result_min:.1f} min')
    print(f'Removed:   {original_min-result_min:.1f} min')
    print(f'Remaining: {len(result)/len(wav)*100:.1f}%')
    print(f'Elapsed:   {time.perf_counter()-started:.1f} sec')
    print(f'Saved to:  {target}')
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, wave.Error, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f'Error: {exc}')
    except KeyboardInterrupt:
        sys.exit('\nCancelled.')
