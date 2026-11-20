"""Compare sequential and parallel fixture discovery in isolated local services."""
import argparse
from itertools import product
import json
from pathlib import Path
import time

if __package__:
    from .smoke import local_services, locate_research_python, sign_in, wait_for_run
else:
    from smoke import local_services, locate_research_python, sign_in, wait_for_run


PROFILES = [
    ('python', ['Python', 'SQL', 'Git'], 0, ['Remote']),
    ('flutter', ['Flutter', 'Dart', 'Git'], 0, ['Bengaluru']),
    ('frontend', ['JavaScript', 'React', 'CSS'], 0, ['Remote']),
    ('senior', ['Python', 'Kubernetes', 'AWS'], 6, ['Remote']),
    ('no_location_match', ['Python'], 0, ['Tokyo']),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--research-python', type=Path)
    parser.add_argument('--repeats', type=int, default=4, choices=range(1, 11))
    parser.add_argument('--output', type=Path, default=Path('data/evaluation.json'))
    args = parser.parse_args()
    try:
        research_python = locate_research_python(args.research_python)
    except ValueError as exc:
        parser.error(str(exc))

    results = []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with local_services(research_python, 'fixture') as (client, store):
        email = 'evaluation@example.test'
        owner = sign_in(client, store, email)
        for repeat, (scenario, skills, experience, locations) in product(range(args.repeats), PROFILES):
            architectures = ('sequential', 'parallel') if repeat % 2 == 0 else ('parallel', 'sequential')
            for architecture in architectures:
                started = time.perf_counter()
                run_id = None
                report = None
                error = None
                try:
                    run_id = store.create_run({
                        'profile': {
                            'name': 'Evaluation candidate', 'email': email, 'role': scenario,
                            'skills': skills, 'experience_years': experience, 'locations': locations,
                            'verified': True,
                        },
                        'architecture': architecture, 'source': 'fixtures', 'ranking_only': True,
                    }, user_id=owner)
                    wait_for_run(client, run_id)
                    response = client.get(f'/api/runs/{run_id}/report')
                    response.raise_for_status()
                    report = response.json()
                except Exception as exc:
                    error = f'{type(exc).__name__}: {exc}'
                results.append({
                    'scenario': scenario, 'architecture': architecture, 'repeat': repeat,
                    'run_id': run_id, 'wall_seconds': round(time.perf_counter() - started, 3),
                    'success': error is None, 'error': error, 'inference': 'fixture',
                    'model_cost_usd': 0, 'report': report,
                })
                args.output.write_text(json.dumps(results, indent=2) + '\n')
                status = 'PASS' if error is None else 'FAIL'
                print(f'{len(results)}: {scenario} / {architecture}: {status}', flush=True)
    print(f'Saved {len(results)} fixture records to {args.output}.')
    return int(any(not row['success'] for row in results))


if __name__ == '__main__':
    raise SystemExit(main())
