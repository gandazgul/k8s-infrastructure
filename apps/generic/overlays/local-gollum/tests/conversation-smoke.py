import urllib.request,json,time,statistics
url='http://local-gollum-ollama:11434/api/chat'
cases=[('What is the capital of France?','paris'),('What is seven times eight?','56'),('How many minutes are in two hours?','120'),('What is the capital of Japan?','tokyo'),('What planet is called the red planet?','mars'),('What gas do plants absorb from the air?','carbon dioxide'),('What is the freezing point of water in Celsius?','0'),('Convert one kilometer to meters.','1000'),('What is the opposite of north?','south'),('Who wrote Pride and Prejudice?','austen')]
rows=[]
for q,expected in cases:
 d={'model':'qwen3.5:9b','messages':[{'role':'system','content':'Answer the question accurately in one very short sentence. Use digits for numbers. Plain text only.'},{'role':'user','content':q}],'stream':False,'think':False,'options':{'temperature':0,'num_ctx':4096,'num_predict':64}}
 t=time.monotonic()
 try:
  r=json.load(urllib.request.urlopen(urllib.request.Request(url,data=json.dumps(d).encode(),headers={'Content-Type':'application/json'}),timeout=120));a=r.get('message',{}).get('content','');row={'q':q,'answer':a,'seconds':round(time.monotonic()-t,3),'pass':expected in a.lower().replace(',',''),'load_s':round(r.get('load_duration',0)/1e9,3),'tokens':r.get('eval_count')}
 except Exception as e: row={'q':q,'error':str(e),'seconds':round(time.monotonic()-t,3),'pass':False}
 rows.append(row);print(json.dumps(row),flush=True)
print(json.dumps({'summary':{'passed':sum(r['pass'] for r in rows),'total':len(rows),'median_full_response_s':statistics.median(r['seconds'] for r in rows),'max_full_response_s':max(r['seconds'] for r in rows)}}),flush=True)
