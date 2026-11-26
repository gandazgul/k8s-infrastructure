import asyncio,urllib.request,json,time,io,wave,audioop,re,statistics
from wyoming.client import AsyncTcpClient
from wyoming.asr import Transcribe,Transcript
from wyoming.audio import AudioStart,AudioChunk,AudioStop
phrases=['What is the capital of France?','What is the capital of Japan?','Is the kitchen light on?','Is the living room light off?','What is the temperature in the bedroom?','Are any windows open?','Is the front door closed?','How many lights are on?','What is the humidity in the kitchen?','Is the television playing?','Tell me a short joke.','What is seven times eight?','How many minutes are in two hours?','Why is the sky blue?','What planet is called the red planet?','Give me a simple dinner idea.','What is the opposite of north?','Who wrote Pride and Prejudice?','Please repeat your last answer.','What did I ask you before that?']
def norm(s):return re.sub(r'[^a-z0-9 ]','',s.lower()).strip()
def synth(text):
 data={'model':'kokoro','input':text,'voice':'am_adam','response_format':'wav','stream':False}
 raw=urllib.request.urlopen(urllib.request.Request('http://kokoro-tts:8880/v1/audio/speech',data=json.dumps(data).encode(),headers={'Content-Type':'application/json'}),timeout=60).read()
 with wave.open(io.BytesIO(raw)) as f:
  pcm=f.readframes(f.getnframes());rate=f.getframerate();width=f.getsampwidth();channels=f.getnchannels()
 if channels!=1:pcm=audioop.tomono(pcm,width,0.5,0.5)
 if width!=2:pcm=audioop.lin2lin(pcm,width,2)
 if rate!=16000:pcm=audioop.ratecv(pcm,2,1,rate,16000,None)[0]
 return pcm
async def main():
 rows=[]
 for phrase in phrases:
  try:
   pcm=synth(phrase)
   async with asyncio.timeout(90),AsyncTcpClient('local-gollum-stt',10300) as c:
    await c.write_event(Transcribe(language='en').event());await c.write_event(AudioStart(rate=16000,width=2,channels=1).event())
    for i in range(0,len(pcm),3200):await c.write_event(AudioChunk(audio=pcm[i:i+3200],rate=16000,width=2,channels=1).event())
    t=time.monotonic();await c.write_event(AudioStop().event())
    while True:
     e=await c.read_event()
     if e is None:raise RuntimeError('Connection closed without transcript')
     if Transcript.is_type(e.type):text=Transcript.from_event(e).text;break
     if e.type=='error':raise RuntimeError(str(e.data))
   row={'phrase':phrase,'transcript':text,'stt_seconds':round(time.monotonic()-t,3),'exact_normalized':norm(phrase)==norm(text)}
  except Exception as e:row={'phrase':phrase,'error':str(e),'exact_normalized':False}
  rows.append(row);print(json.dumps(row),flush=True)
 times=[r['stt_seconds'] for r in rows if 'stt_seconds'in r];print(json.dumps({'summary':{'exact_normalized':sum(r['exact_normalized']for r in rows),'total':len(rows),'median_stt_s':statistics.median(times)if times else None,'max_stt_s':max(times)if times else None}}),flush=True)
asyncio.run(main())
