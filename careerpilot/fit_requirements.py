"""Read conservative, traceable fit signals from official position descriptions."""
import re

ROLE_ALIGNMENT_MIN = 70

ELIGIBILITY_QUESTIONS = {
    'Current student status': ('Are you currently enrolled as a student?', 'select'),
    'Authorization to work in India': ('Are you authorized to work in India?', 'select'),
    'Public GitHub profile': ('What is your public GitHub profile URL?', 'url'),
}

ELIGIBILITY_FACTS = {
    'Current student status': 'current student status',
    'Authorization to work in India': 'authorized to work in india',
    'Public GitHub profile': 'public github profile',
}


def valid_github_profile(value):
    return bool(re.fullmatch(r'https://github\.com/[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?/?', value, re.I))

TECHNOLOGIES = (
    'C++', 'C#', 'Go', 'Python', 'Swift', 'React', 'Flutter', 'Java', 'JavaScript',
    'TypeScript', 'SQL', 'HTML', 'CSS', 'Git', 'Node.js', 'FastAPI', 'PostgreSQL',
    'Docker', 'Kubernetes', 'AWS', 'Azure', 'Linux', '.NET', 'REST API',
)
EXPERIENCE = re.compile(
    r'\b(\d{1,2})(?:\s*(?:[-–—]|to)\s*\d{1,2}|\s*\+)?\s+years?'
    r'\s+(?:of\s+)?(?:relevant\s+|professional\s+|prior\s+|hands-on\s+)?'
    r'(?:experience|software development|backend engineering)\b', re.I,
)
NO_EXPERIENCE = re.compile(
    r'\b(?:no (?:prior |professional )?experience (?:is )?required|'
    r'recent graduate(?:s)?\s+or\s+up to (?:one|1) year)\b', re.I,
)


def location_matches(location, preferences):
    def normalize(value):
        value = value.casefold()
        value = re.sub(r'\bbangalore\b', 'bengaluru', value)
        return re.sub(r'\bgurgaon\b', 'gurugram', value)

    location = normalize(location)
    return any(re.search(r'(?<!\w)' + re.escape(normalize(value)) + r'(?!\w)', location)
               for value in preferences)


def requirements_for(job):
    description = job.description
    evidence = {}
    skills = list(job.skills)
    experience = job.min_experience
    if not job.synthetic and not skills:
        for skill in TECHNOLOGIES:
            # Lowercase "go" is commonly a verb. Capitalized Go or Golang is a language signal.
            if skill == 'Go':
                pattern = re.compile(r'\b(?:Go|Golang)\b')
            else:
                pattern = re.compile(r'(?<!\w)' + re.escape(skill) + r'(?!\w)', re.I)
            match = pattern.search(description)
            if match:
                skills.append(skill)
                evidence['skill:' + skill] = description[max(0, match.start() - 35):match.end() + 35].strip()
    if not job.synthetic and experience is None:
        candidates = {}
        for match in EXPERIENCE.finditer(description):
            prefix = description[max(0, match.start() - 32):match.start()]
            if not re.search(r'(?:up to|preferred|ideally)\s*$', prefix, re.I):
                candidates.setdefault(int(match[1]), match[0])
        no_experience = NO_EXPERIENCE.search(description)
        if no_experience:
            candidates.setdefault(0, no_experience[0])
        if len(candidates) == 1:
            experience, source = next(iter(candidates.items()))
            evidence['min_experience'] = source
    return skills, experience, evidence


def eligibility_checks(job, candidate_evidence):
    if job.synthetic:
        return []
    facts = {key.strip().casefold(): value.strip().casefold()
             for key, value in (candidate_evidence or {}).get('confirmed_facts', {}).items()}
    checks = []
    rules = [
        (r'\b(?:active student status|student status|currently enrolled|current student|currently pursuing (?:a |an )?(?:degree|b\.?\s?tech|b\.?\s?e\.?))\b',
         'current student status', 'Current student status'),
        (r'\b(?:authorized to work in india|work authorization in india|work authorisation in india)\b',
         'authorized to work in india', 'Authorization to work in India'),
    ]
    for pattern, key, label in rules:
        match = re.search(pattern, job.description, re.I)
        if match:
            answer = facts.get(key)
            if answer not in {'yes', 'true'}:
                checks.append(f'{label}: ' + ('not met' if answer in {'no', 'false'} else 'unverified'))
    if re.search(r'\b(?:public github profile[^.!?\n]{0,140}\b(?:mandatory|required)|'
                 r'(?:mandatory|required)\s+public github profile)\b', job.description, re.I):
        answer = facts.get('public github profile', '')
        if not valid_github_profile(answer):
            checks.append('Public GitHub profile: ' + ('not met' if answer in {'no', 'false'} else 'unverified'))
    return checks
