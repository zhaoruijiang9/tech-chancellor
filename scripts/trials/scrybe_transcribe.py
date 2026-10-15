"""Reviewed Scrybe 0.2.1 + tiny model; public bounded PCM WAV only."""
import base64,hashlib,io,json,os,resource,subprocess,time,wave
from pathlib import Path

p=json.loads(Path('/input/payload.txt').read_text())
if p.get('language') not in {'en','zh'}:raise ValueError('TESTED_LANGUAGE_REQUIRED')
encoded=p['wav_base64']
if not isinstance(encoded,str) or not 1<=len(encoded)<=1000000:raise ValueError('AUDIO_INPUT_BOUND')
raw=base64.b64decode(encoded,validate=True)
with wave.open(io.BytesIO(raw)) as w:
    duration=w.getnframes()/w.getframerate()
    if w.getparams()[:3]!=(1,2,16000) or not 0<duration<=25:raise ValueError('PCM16_MONO_16KHZ_25S_REQUIRED')
audio=Path('/tmp/selected-public.wav');audio.write_bytes(raw)
model=Path('/home/node/build/model/ggml-tiny.bin')
if model.stat().st_size!=77691713 or hashlib.sha256(model.read_bytes()).hexdigest()!='be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21':raise ValueError('MODEL_BINDING')
# The original hf-hub cache lookup uses refs/main + snapshot/file. Only tiny
# refs/symlinks and bundled VAD may be written to the disposable /tmp cache.
cache=Path('/tmp/hf/hub/models--ggerganov--whisper.cpp');revision='0'*40
(cache/'refs').mkdir(parents=True);(cache/'refs/main').write_text(revision)
snapshot=cache/'snapshots'/revision;snapshot.mkdir(parents=True);(snapshot/'ggml-tiny.bin').symlink_to(model)
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','LANG':'C.UTF-8','HF_HOME':'/tmp/hf','HF_HUB_OFFLINE':'1'}
started=time.monotonic()
r=subprocess.run(['/home/node/build/scrybe',str(audio),'--model','tiny','--lang',p['language'],
    '--offline','--json','--jobs','1','--threads','1','--no-color'],env=env,capture_output=True,text=True,timeout=100)
result={'exit_code':r.returncode,'audio_sha256':hashlib.sha256(raw).hexdigest(),'audio_seconds':duration,
        'seconds':round(time.monotonic()-started,3),'peak_child_rss_kib':resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        'model':'tiny','network':'NONE','stderr':r.stderr[-4000:]}
if r.returncode:result['failure_stdout']=r.stdout[-2000:]
else:
    upstream=json.loads(r.stdout)
    result['transcript']={k:upstream[k] for k in ['schema_version','model','language','duration']}
    result['transcript']['segments']=[{k:s[k] for k in ['start','end','text']} for s in upstream['segments']]
    result['word_data']='OMITTED: word timing is unqualified; Mandarin word token export contains replacement characters. Original trial output is retained separately.'
text=json.dumps(result,ensure_ascii=False)
if len(text.encode())>65536:raise ValueError('TRANSCRIPT_OUTPUT_BOUND')
Path('/output/result.json').write_text(text)
