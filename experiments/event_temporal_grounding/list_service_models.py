"""Read model identifiers only; never print credentials or configuration."""
import json
import urllib.request
from dotenv import dotenv_values
import experiment as e

plan=e.read(e.RUN/'plan.json');cfg=dotenv_values(e.ROOT/'.env',encoding='utf-8-sig')
assert cfg['MODEL_BASE_URL'].rstrip('/')==plan['provider']
req=urllib.request.Request(plan['provider']+'/models',headers={'Authorization':'Bearer '+cfg['MODEL_API_KEY']})
with urllib.request.urlopen(req,timeout=30) as response:data=json.loads(response.read())
models=[{k:r[k] for k in ['id','object','owned_by'] if k in r} for r in data.get('data',[])]
e.write(e.RUN/'service_model_inventory.json',dict(models=models,note='Read-only model catalog; listed aliases do not independently verify underlying weights.'))
print(json.dumps(models,ensure_ascii=False))
