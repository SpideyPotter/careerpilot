"""Reproducible two-pattern fixture pilot; not a model-quality benchmark.

Run against a running local server. Default: 2 patterns x 5 profiles x 4 repeats.
No real employer submissions. Raw records include failures instead of dropping them.
"""
import argparse
import json
import os
from pathlib import Path
import time
import uuid
import httpx

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',default='http://localhost:8000')
    parser.add_argument('--repeats',type=int,default=4)
    parser.add_argument('--output',default='data/evaluation.json')
    args=parser.parse_args()
    if not 1<=args.repeats<=10:parser.error('repeats must be 1–10')
    profiles=[('python',['Python','SQL','Git'],0,['Remote']),('flutter',['Flutter','Dart','Git'],0,['Bengaluru']),
              ('frontend',['JavaScript','React','CSS'],0,['Remote']),('senior',['Python','Kubernetes','AWS'],6,['Remote']),
              ('no_location_match',['Python'],0,['Tokyo'])]
    results=[]
    with httpx.Client(base_url=args.url,trust_env=False,timeout=30,headers={'Authorization':'Bearer '+os.getenv('CP_API_TOKEN','')}) as c:
        config=c.get('/api/config');config.raise_for_status()
        if config.json()['inference']!='fixture':raise SystemExit('This pilot intentionally requires fixture inference.')
        for repeat in range(args.repeats):
            for scenario,skills,experience,locations in profiles:
                for architecture in (['sequential','parallel'] if repeat%2==0 else ['parallel','sequential']):
                    start=time.perf_counter();run_id=None;error=None;report=None
                    try:
                        response=c.post('/api/runs',json={'profile':{'name':'Evaluation candidate','email':uuid.uuid4().hex+'@example.test','role':scenario,'skills':skills,'experience_years':experience,'locations':locations,'verified':True},'architecture':architecture})
                        response.raise_for_status();run_id=response.json()['run_id'];deadline=time.monotonic()+180
                        while time.monotonic()<deadline:
                            response=c.get('/api/runs/'+run_id);response.raise_for_status();run=response.json()
                            if run['status'] not in {'queued','running'}:break
                            time.sleep(.5)
                        else:raise TimeoutError('180-second run cap')
                        if run['status']!='completed':raise RuntimeError(run['error'] or run['status'])
                        for app in run['applications']:
                            r=c.post('/api/applications/'+app['id']+'/approve',json={'version':app['version'],'payload_hash':app['payload_hash']});r.raise_for_status();app=r.json()
                            c.post('/api/applications/'+app['id']+'/submit',json={'version':app['version'],'payload_hash':app['payload_hash']}).raise_for_status()
                        report=c.get('/api/runs/'+run_id+'/report').json()
                    except Exception as exc:error=type(exc).__name__+': '+str(exc)
                    results.append({'scenario':scenario,'architecture':architecture,'repeat':repeat,'run_id':run_id,'wall_seconds':round(time.perf_counter()-start,3),'success':error is None,'error':error,'inference':'fixture','model_cost_usd':0,'report':report})
                    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(results,indent=2))
                    print(f'{len(results)}: {scenario} / {architecture}: '+('PASS' if error is None else 'FAIL'),flush=True)
    print(f'Saved {len(results)} records. Fixture timings do not establish LLM quality or cost.')

if __name__=='__main__':main()
