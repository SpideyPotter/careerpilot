"""Regenerate tables and charts from saved trials without invoking models."""
import argparse
import csv
from collections import Counter
import json
from pathlib import Path
from careerpilot.evaluation import summarize
from scripts.benchmark_agents import plot, save


def render(root):
    rows=[]
    for path in sorted(root.glob('trial-*/result.json')):
        row=json.loads(path.read_text())
        if row['execution_failed'] or row.get('errors') or row.get('runner_error'):
            row['estimated_cost_usd']=None
        workflow_events=list(path.parent.glob('workflow/*/events.json'))
        if workflow_events:
            saved_events=json.loads(workflow_events[0].read_text())
            row['a2a_operations']=[e['operation'] for e in saved_events if e['agent']=='A2A' and e['status']=='ok' and e['detail'].get('protocol_task_id')]
            row['a2a_rank_and_draft_verified']=all(op in row['a2a_operations'] for op in ['rank','draft'])
        else:
            row['a2a_rank_and_draft_verified']=False
        if row['execution_failed']:
            row['failure_category']='execution_failed'
            workflow=list(path.parent.glob('workflow/*/events.json'))
            if workflow:
                events=json.loads(workflow[0].read_text())
                for event in events:
                    if event['agent']!='ADK.reviewer' or event['status']!='error': continue
                    allowed={r['id'] for r in event['detail'].get('input_refs',[])}
                    for response in event['detail'].get('raw_responses',[]):
                        try: findings=json.loads(response['text']).get('findings',[])
                        except (ValueError,KeyError): continue
                        if any(not f.get('evidence_refs') or not set(f['evidence_refs']).issubset(allowed) for f in findings):
                            row['failure_category']='review_invalid_evidence_refs'
        rows.append(row)
    if not rows: raise ValueError('No saved trials')
    summary=summarize(rows); save(root/'summary.json',summary)
    (root/'results.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
    fields=['trial','case_id','persona','prompt_style','repetition','inference','status','model_execution','wall_seconds','quality_score','task_success','execution_failed','estimated_cost_usd']
    with (root/'results.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    plot(root,rows)
    lines=['# Agent workflow evaluation', '', f"Mode: **{rows[0]['inference']}**. Completed trials: **{len(rows)}**. All failures included.", '',
        '| Prompt style | n | Task success | Failures | Median wall seconds | P95 seconds | Priced runs |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for style,s in summary.items():
        lines.append(f"| {style} | {s['n']} | {s['task_success_rate']:.0%} | {s['failures']} | {s['median_wall_seconds']:.2f} | {s['p95_wall_seconds']:.2f} | {s['priced_runs']} |")
    categories=dict(Counter(r.get('failure_category') for r in rows if r['execution_failed']))
    save(root/'failure-analysis.json',categories)
    priced=[r['estimated_cost_usd'] for r in rows if r['estimated_cost_usd'] is not None]
    lines += ['',f"Total trial wall time: {sum(r['wall_seconds'] for r in rows):.1f} seconds.",
        f"Verified full model workflows: {sum(r.get('model_execution')=='verified' for r in rows)}.",
        f"Paid-tier equivalent estimate for {len(priced)} priced trials: " + (f"${sum(priced):.6f}." if priced else 'unavailable.'),
        f"Verified A2A rank and draft handoffs: {sum(r['a2a_rank_and_draft_verified'] for r in rows)}.",
        'Actual billed cost: unavailable (null). Missing usage and failed calls prevent a complete bill estimate.', '',
        '![Time and quality boxplots](boxplots.png)', '',
        'This is a synthetic policy-focused pilot on one ADK/A2A/CrewAI architecture. Prompt styles are not different architectures. '
        'Repeated persona cases are paired samples, not independent scenario coverage. No employer submissions were performed. '
        'Wall time includes worker startup/shutdown. Correct needs_input outcomes count as task success. '
        'See docs/AGENT_BENCHMARK.md for the rubric, dataset and limitations.', '',
        '| Persona | Trials | Successful tasks | Failures |', '|---|---:|---:|---:|']
    for persona in sorted({r['persona'] for r in rows}):
        subset=[r for r in rows if r['persona']==persona]
        lines.append(f"| {persona} | {len(subset)} | {sum(r['task_success'] for r in subset)} | {sum(r['execution_failed'] for r in subset)} |")
    pricing_path=root/'pricing.json'
    if rows[0]['inference']=='model' and pricing_path.exists():
        pricing=json.loads(pricing_path.read_text())
        manifest=json.loads((root/'manifest.json').read_text())
        if pricing.get('models')==[manifest.get('crew_model'),manifest.get('review_model')]:
            recorded=[usage for row in rows for usage in row.get('partial_usage_records',[])]
            estimated=sum(((v['input_tokens']-v['cached_tokens'])*pricing['input_usd_per_million']+
                v['cached_tokens']*pricing['cached_input_usd_per_million']+v['output_tokens']*pricing['output_usd_per_million'])/1e6 for v in recorded)
            save(root/'cost-coverage.json',dict(reported_stage_records=len(recorded),
                estimated_reported_tokens_usd=estimated,cost_usd=None,
                note='Paid-tier equivalent for reported tokens, including failed trials. Unreported call usage excluded; not a complete experiment bill.'))
            lines += ['', f'Paid-tier equivalent of all reported tokens (including failed trials): ${estimated:.6f} across {len(recorded)} stage records. Unreported call usage is excluded; this is not the total bill.']
    lines += ['', 'Failure categories: '+json.dumps(categories)+'.']
    (root/'report.md').write_text('\n'.join(lines)+'\n')
    return summary

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('directory',type=Path)
    print(json.dumps(render(parser.parse_args().directory),indent=2))
