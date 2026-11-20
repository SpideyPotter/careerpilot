"""Employer field definitions are shared. Answers are scoped to the account."""
import re
from urllib.parse import urlsplit

from sqlalchemy import Column, JSON, MetaData, String, Table, delete, insert, select
from sqlalchemy.exc import IntegrityError

from .policy import digest

metadata = MetaData()
questions = Table(
    'reusable_form_questions', metadata,
    Column('id', String, primary_key=True),
    Column('label', String, nullable=False),
    Column('field_type', String, nullable=False),
    Column('options', JSON, nullable=False),
)
answers = Table(
    'reusable_form_answers', metadata,
    Column('user_id', String, primary_key=True),
    Column('question_id', String, primary_key=True),
    Column('value', String, nullable=False),
)
SENSITIVE = re.compile(
    r'password|passcode|security question|social security|passport|\bssn\b|aadhaar|bank|'
    r'disabilit|medical|gender|ethnicity|veteran|religion|race|consent|certify|agree|'
    r'salary|compensation|why |this role|this position|our company|references?|'
    r'contact person|\bdate of birth\b|\bcompany\b|\bemployer\b|\bjob\b',
    re.I,
)


def question_definition(field, url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname:
        return None
    label = ' '.join(field['label'].strip().rstrip('*').split())
    # Searchable dropdowns (Greenhouse school, degree, city) load options as you type, so they are
    # remembered as typed text; filling picks only an exact or single matching option.
    searchable = field['type'] == 'combobox' and field.get('widget') == 'select-input'
    if (field.get('disabled') or (field['type'] not in {'text', 'email', 'tel', 'url', 'number', 'date', 'select'}
                                  and not searchable)
            or not 3 <= len(label) <= 140 or not label[0].isalpha()
            or re.search(r'[@<>\d]', label) or SENSITIVE.search(label)):
        return None
    options = [option['label'] for option in field.get('options', [])
               if option['value'] and option['label'].strip()]
    if field['type'] == 'select' and (not options or len(set(options)) != len(options)):
        return None
    if len(options) > 60 or any(len(option) > 120 or re.search(r'[@<>]', option) for option in options):
        return None
    key = digest([label.casefold(), field['type'], sorted(options)])
    return {'id': key, 'label': label, 'field_type': field['type'], 'options': options}


def remember_question(store, definition):
    try:
        with store.engine.begin() as connection:
            connection.execute(insert(questions).values(**definition))
    except IntegrityError:
        pass


def remembered_answers(store, user_id):
    with store.engine.connect() as connection:
        return dict(connection.execute(select(answers.c.question_id, answers.c.value).where(
            answers.c.user_id == user_id,
        )).all())


def onboarding_questions(store, user_id):
    existing = remembered_answers(store, user_id)
    with store.engine.connect() as connection:
        return [{**row, 'answer': existing.get(row['id'], '')} for row in connection.execute(
            select(questions).order_by(questions.c.label, questions.c.id).limit(100),
        ).mappings()]


def save_answers(store, user_id, values, *, connection=None):
    if connection is None:
        with store.engine.begin() as transaction:
            return save_answers(store, user_id, values, connection=transaction)
    selected = connection.execute(select(questions).where(questions.c.id.in_(values))).mappings().all()
    if len(selected) != len(values):
        raise ValueError('An application question changed. Refresh the profile.')
    for question in selected:
        key = question['id']
        value = values[key].strip()
        if not value:
            connection.execute(delete(answers).where(answers.c.user_id == user_id, answers.c.question_id == key))
            continue
        if len(value) > 500 or (question['field_type'] == 'select' and value not in question['options']):
            raise ValueError('Enter a valid answer for the employer question.')
        if store.engine.dialect.name == 'sqlite':
            from sqlalchemy.dialects.sqlite import insert as upsert
        else:
            from sqlalchemy.dialects.postgresql import insert as upsert
        connection.execute(upsert(answers).values(user_id=user_id, question_id=key, value=value)
                           .on_conflict_do_update(index_elements=['user_id', 'question_id'], set_={'value': value}))


def field_answer(field, saved):
    if field['type'] == 'select':
        values = [option['value'] for option in field['options'] if option['label'] == saved]
        return values[0] if len(values) == 1 else None
    return saved
