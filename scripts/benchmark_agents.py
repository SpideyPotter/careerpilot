"""Paired, randomized end-to-end benchmark; never approves or submits applications."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import time
from careerpilot.evaluation import grade, normalize_usage, summarize, git_provenance, PROMPT_STYLES
from careerpilot.model_config import load_model_environment

if __package__:
    from .smoke import locate_research_python
else:
    from smoke import locate_research_python


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def plot(root, rows):
    os.environ.setdefault('MPLCONFIGDIR', '/tmp/careerpilot-matplotlib')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    styles = list(PROMPT_STYLES)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for ax, key, title in zip(axes, ['wall_seconds', 'quality_score'], ['End-to-end wall time (seconds)', 'Rubric score (0–1)']):
        ax.boxplot([[r[key] for r in rows if r['prompt_style'] == s] for s in styles], tick_labels=styles)
        ax.set_title(title)
        ax.grid(axis='y', alpha=.3)
        if key == 'quality_score': ax.set_ylim(0, 1.05)
    fig.suptitle(f"{rows[0]['inference'].upper()} benchmark · n={len(rows)} · failures included")
    fig.tight_layout()
    fig.savefig(root / 'boxplots.png', dpi=160)
    fig.savefig(root / 'boxplots.svg')
    plt.close(fig)
    personas = sorted({r['persona'] for r in rows})
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.boxplot([[r['wall_seconds'] for r in rows if r['persona'] == p] for p in personas], tick_labels=personas)
    ax.set_ylabel('End-to-end wall time (seconds)')
    ax.set_title('Runtime by persona · both prompt styles · failures included')
    ax.tick_params(axis='x', labelrotation=12)
    fig.tight_layout(); fig.savefig(root / 'persona-runtime.png', dpi=160); plt.close(fig)
    cost_rows = [r for r in rows if r['estimated_cost_usd'] is not None]
    if cost_rows:
        fig, ax = plt.subplots(figsize=(6,4))
        ax.boxplot([[r['estimated_cost_usd'] for r in cost_rows if r['prompt_style']==s] for s in styles],tick_labels=styles)
        ax.set_ylabel('Estimated USD (available complete usage only)')
        fig.tight_layout(); fig.savefig(root / 'cost-boxplot.png',dpi=160); plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inference', choices=['fixture','model'], default='fixture')
    parser.add_argument('--dataset', type=Path, default=Path('benchmarks/dataset-v1.json'))
    parser.add_argument('--repetitions', type=int, default=2)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--timeout', type=float, default=180)
    parser.add_argument('--research-python', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--pricing', type=Path, help='Explicit model pricing JSON; no built-in price assumptions')
    args=parser.parse_args()
    if args.repetitions < 1 or args.timeout <= 0: parser.error('Repetitions and timeout must be positive')
    try:
        research_python = locate_research_python(args.research_python)
    except ValueError as exc:
        parser.error(str(exc))
    load_model_environment()
    if args.inference=='model' and not all(os.getenv(k) for k in ['CP_CREW_MODEL','CP_REVIEW_MODEL']):
        parser.error('Configure CP_CREW_MODEL and CP_REVIEW_MODEL in .env')
    root=(args.output or Path('data/agent-evaluations')/('benchmark-'+time.strftime('%Y%m%dT%H%M%SZ'))).absolute()
    root.mkdir(parents=True,exist_ok=False,mode=0o700)
    dataset=json.loads(args.dataset.read_text())
    save(root/'dataset.json',dataset)
    pricing=json.loads(args.pricing.read_text()) if args.pricing else None
    if pricing: save(root/'pricing.json',pricing)
    schedule=[(c,s,r) for c in dataset['cases'] for s in PROMPT_STYLES for r in range(args.repetitions)]
    random.Random(args.seed).shuffle(schedule)
    save(root/'manifest.json', dict(inference=args.inference,seed=args.seed,repetitions=args.repetitions,
        runs=len(schedule),dataset_sha256=hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        **git_provenance(),
        crew_model=os.getenv('CP_CREW_MODEL'),review_model=os.getenv('CP_REVIEW_MODEL'),
        architecture='ADK coordinator → official A2A → CrewAI analyst/writer → ADK reviewer',
        prompt_styles=PROMPT_STYLES, timeout_seconds=args.timeout,
        source_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path('careerpilot/agents/fit_analyst.py'),Path('careerpilot/agents/application_writer.py'),Path('careerpilot/agents/application_reviewer.py'),Path('careerpilot/evaluation.py')]},
        scope='Frozen synthetic inputs through final review; excludes live search, UI and employer submission',
        schedule=[dict(case=c['id'],style=s,repetition=r) for c,s,r in schedule],pricing=pricing))
    rows=[]
    for index,(case,style,repetition) in enumerate(schedule):
        trial=root/f'trial-{index+1:03d}';trial.mkdir(mode=0o700)
        save(trial/'input.json',case['input']) # labels deliberately excluded
        env=dict(os.environ,CP_DATABASE_URL='sqlite:///'+str(trial/'state.db'),CP_PROMPT_STYLE=style,
            CP_FIT_RECORD_DIR=str(trial/'analyst'),CP_WRITER_RECORD_DIR=str(trial/'writer'),
            CP_ENABLE_BROWSER_SUBMIT='0')
        command=[sys.executable,'-m','scripts.review_application','--inference',args.inference,
            '--input',str(trial/'input.json'),'--output',str(trial/'workflow'),
            '--timeout',str(args.timeout),'--research-python',str(research_python)]
        start=time.perf_counter(); runner_error=None
        with (trial/'runner.log').open('w') as logfile:
            try:
                process=subprocess.Popen(command,env=env,stdout=logfile,stderr=subprocess.STDOUT,start_new_session=True)
                process.wait(timeout=args.timeout+50)
                if process.returncode: runner_error='runner_nonzero_exit'
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGTERM)
                try: process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL); process.wait()
                runner_error='runner_deadline'
        wall=time.perf_counter()-start
        paths=list((trial/'workflow').glob('*/report.json'))
        report=json.loads(paths[0].read_text()) if paths else {'status':'failed'}
        artifacts=json.loads(paths[0].with_name('artifacts.json').read_text()) if paths else []
        events=json.loads(paths[0].with_name('events.json').read_text()) if paths else []
        tokens=[]; missing=False
        for role in ['analyst','writer']:
            for record_path in (trial/role).glob('*/run.json'):
                record=json.loads(record_path.read_text())
                value=normalize_usage(record.get('token_usage'))
                if value is None: missing=True
                else: tokens.append(value)
        for event in events:
            if event['agent']=='ADK.reviewer' and event['operation']=='review':
                value=normalize_usage(event['detail'].get('reported_token_usage'))
                if value is None: missing=True
                else: tokens.append(value)
        usage=None if missing or not tokens else {k:sum(t[k] for t in tokens) for k in tokens[0]}
        estimate=None
        # One shared tariff is allowed only when caller explicitly prices both configured models equally.
        if usage and not report.get('errors') and report.get('status')!='failed' and not runner_error and pricing and args.inference=='model' and pricing.get('models')==[os.getenv('CP_CREW_MODEL'),os.getenv('CP_REVIEW_MODEL')]:
            estimate=((usage['input_tokens']-usage['cached_tokens'])*pricing['input_usd_per_million']+
                usage['cached_tokens']*pricing['cached_input_usd_per_million']+
                usage['output_tokens']*pricing['output_usd_per_million'])/1e6
        row=dict(trial=index+1,case_id=case['id'],persona=case['persona'],prompt_style=style,repetition=repetition,
            inference=args.inference,status=report.get('status'),model_execution=report.get('model_execution','unverified'),
            wall_seconds=wall,workflow_seconds=report.get('duration_seconds'),reported_token_usage=usage,
            partial_usage_records=tokens,cost_usd=None,estimated_cost_usd=estimate,runner_error=runner_error,
            errors=report.get('errors',[]),**grade(report,artifacts,case['expected']))
        if runner_error: row.update(task_success=False,execution_failed=True)
        save(trial/'result.json',row);rows.append(row)
        with (root/'results.jsonl').open('a') as f: f.write(json.dumps(row)+'\n')
        print(f"{index+1}/{len(schedule)} {case['id']} {style}: {row['status']} ({wall:.1f}s)",flush=True)
    save(root/'summary.json',summarize(rows))
    fields=['trial','case_id','persona','prompt_style','repetition','inference','status','wall_seconds','quality_score','task_success','execution_failed','estimated_cost_usd']
    with (root/'results.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    plot(root,rows)
    from scripts.report_benchmark import render
    render(root)
    print(str(root),flush=True)

if __name__=='__main__': main()
