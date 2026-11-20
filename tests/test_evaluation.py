import json
from pathlib import Path
import pytest
from careerpilot.contracts import Profile, JobBatch
from careerpilot.agents.application_reviewer import Questions
from careerpilot.evaluation import grade, normalize_usage, summarize, prompt_prefix


def test_dataset_contracts_and_pairing():
    dataset=json.loads(Path('benchmarks/dataset-v1.json').read_text())
    assert len(dataset['cases'])==10
    assert len({c['id'] for c in dataset['cases']})==10
    for case in dataset['cases']:
        value=case['input']
        Profile.model_validate(value['profile'])
        JobBatch.model_validate(value['jobs'])
        Questions.model_validate(value['questions'])
        assert 'expected' not in value
        assert all(j['synthetic'] and 'example.invalid' in j['url'] for j in value['jobs']['jobs'])


def test_failure_retained_in_quality():
    expected={'decision':'pass','eligibility':{'fit':'eligible'}}
    result=grade({'status':'failed'},[],expected)
    assert result['execution_failed'] and not result['task_success']
    assert not result['checks']['expected_decision']
    assert not result['checks']['eligibility_accuracy']


def test_usage_null_and_reasoning():
    assert normalize_usage(None) is None
    assert normalize_usage({'total_tokens':5}) is None
    assert normalize_usage({'prompt_token_count':10,'candidates_token_count':3,'thoughts_token_count':2})=={
        'input_tokens':10,'output_tokens':5,'cached_tokens':0}
    assert normalize_usage({'prompt_tokens':10,'completion_tokens':5})['output_tokens']==5


def test_prompt_style_validation(monkeypatch):
    monkeypatch.setenv('CP_PROMPT_STYLE','evidence_first')
    assert 'verified evidence' in prompt_prefix()
    monkeypatch.setenv('CP_PROMPT_STYLE','not-a-strategy')
    with pytest.raises(ValueError): prompt_prefix()


def test_summary_does_not_drop_failed_times():
    rows=[dict(prompt_style='structured',wall_seconds=t,execution_failed=failed,task_success=not failed,
               quality_score=0 if failed else 1,estimated_cost_usd=None) for t,failed in [(1,False),(9,True)]]
    value=summarize(rows)['structured']
    assert value['n']==2 and value['median_wall_seconds']==5
    assert value['failures']==1 and value['estimated_cost_usd'] is None
