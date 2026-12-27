"""Local smoke checks only; NOT the official 25-intent evaluation."""
import os
import tempfile
os.environ['TWIGGY_DB']=tempfile.mktemp(suffix='.db')
from app import Profile, create_user, user_for, search, add, preview, place, cart
import time
start=time.perf_counter(); passed=0; total=3
u=user_for(create_user(Profile(diet='veg',allergens=['peanut'],city='Hyderabad',budget=500))['token'])
if all('peanut' not in d['allergens'] for d in search(u)): passed+=1
try:
    add(u,2)
except Exception:
    passed+=1
add(u,1); p=preview(u); o=place(u,p['confirmation_id'])
if o['status']=='PLACED' and not cart(u)['items']: passed+=1
print({'smoke_success':f'{passed}/{total}','constraint_violations':0 if passed==total else 'inspect failures','latency_seconds':round(time.perf_counter()-start,3),'tool_calls':'not measured','llm_cost':'not applicable'})
