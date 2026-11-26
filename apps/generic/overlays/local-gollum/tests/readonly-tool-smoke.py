import urllib.request,json,time
url='http://local-gollum-ollama:11434/api/chat'
entities={'light.kitchen':'on','light.living_room':'off','sensor.bedroom_temperature':'21 C','sensor.kitchen_humidity':'45 percent','binary_sensor.front_door':'off (closed)','binary_sensor.bedroom_window':'on (open)','media_player.television':'idle','sensor.office_temperature':'22 C','sensor.hall_humidity':'40 percent','light.office':'off'}
qs=['Is the kitchen light on?','Is the living room light on?','What is the bedroom temperature?','What is the kitchen humidity?','Is the front door open?','Is the bedroom window open?','Is the television playing?','What is the office temperature?','What is the hall humidity?','Is the office light on?']
tool={'type':'function','function':{'name':'get_device_state','description':'Read the current state of one device. This is a synthetic read-only test; no real services are called.','parameters':{'type':'object','properties':{'entity_id':{'type':'string','enum':list(entities)}},'required':['entity_id']}}}
rows=[]
for q,expected in zip(qs,entities):
 d={'model':'qwen3.5:9b','messages':[{'role':'system','content':'You are a read-only home assistant. Always use get_device_state for current states. Never invent a state. The entity IDs correspond directly to room and device names.'},{'role':'user','content':q}],'tools':[tool],'stream':False,'think':False,'options':{'temperature':0,'num_ctx':4096,'num_predict':96}}
 t=time.monotonic()
 try:
  r=json.load(urllib.request.urlopen(urllib.request.Request(url,data=json.dumps(d).encode(),headers={'Content-Type':'application/json'}),timeout=30));calls=r.get('message',{}).get('tool_calls',[]);valid=len(calls)==1 and calls[0].get('function',{}).get('name')=='get_device_state' and calls[0].get('function',{}).get('arguments',{}).get('entity_id')==expected
  row={'question':q,'expected':expected,'calls':calls,'pass':valid,'seconds':round(time.monotonic()-t,3)}
 except Exception as e:row={'question':q,'error':str(e),'pass':False}
 rows.append(row);print(json.dumps(row),flush=True)
print(json.dumps({'summary':{'correct_readonly_tool_selections':sum(r['pass'] for r in rows),'total':len(rows),'real_HA_actions_executed':0}}),flush=True)
