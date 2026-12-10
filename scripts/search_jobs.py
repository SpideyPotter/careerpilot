"""Search public jobs through Jobs MCP and record results and source errors."""
import argparse
import asyncio
import json
from pathlib import Path
import time
from typing import get_args
import uuid
from careerpilot.discovery import SearchQuery, SearchSite
from careerpilot.mcp_client import call_tool


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--search-term',required=True)
    parser.add_argument('--location',required=True)
    parser.add_argument('--site',action='append',choices=get_args(SearchSite))
    parser.add_argument('--country',default='India')
    parser.add_argument('--limit',type=int,default=10)
    args=parser.parse_args()
    query=SearchQuery(search_term=args.search_term,location=args.location,sites=args.site or ['indeed'],
                      country=args.country,results_wanted=args.limit)
    folder=Path('data/agent-evaluations/discovery')/uuid.uuid4().hex
    folder.mkdir(parents=True,mode=0o700)
    started=time.time()
    record={'configuration':query.model_dump(),'started':started,'inference':'none',
            'reported_token_usage':None,'cost_usd':None}
    try:
        record['output']=asyncio.run(call_tool('jobs','search_jobspy',{'search':query.model_dump()}))
        record['status']=record['output'].get('status','completed')
    except Exception as exc:
        record.update(status='failed',error_type=type(exc).__name__)
    record.update(ended=time.time(),duration_seconds=time.time()-started)
    path=folder/'report.json';path.write_text(json.dumps(record,indent=2));path.chmod(0o600)
    print(json.dumps({'report':str(path),'status':record['status'],'jobs':len(record.get('output',{}).get('jobs',[]))}))
    return 1 if record['status']=='failed' else 0


if __name__=='__main__':
    raise SystemExit(main())
