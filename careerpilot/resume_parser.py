"""Conservative resume prefill. Extracted text is never user verification."""
import re

HEADINGS={
 'education':{'education','academic qualifications','academic background'},
 'skills':{'skills','technical skills','technical expertise'},
 'projects':{'projects','personal projects','academic projects'},
 'experience':{'experience','work experience','professional experience','internships'},
 'other':{'achievements','achievements & responsibilities','certifications','summary','objective','interests'},
}
MONTH=r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s*20\d{2}'


def prefill_resume(text):
    lines=[re.sub(r'\s+',' ',line).strip() for line in text.splitlines() if line.strip()]
    fields={};sections={key:[] for key in HEADINGS};section=None
    email=re.search(r'[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}',text,re.I)
    if email:fields['email']=email.group(0)
    for line in lines[:4]:
        if not re.search(r'@|\d|https?://|[|—–]',line) and 2<=len(line.split())<=5 and len(line)<100:
            if all(word.lower() not in {'resume','curriculum','vitae','skills','education'} for word in line.split()):
                fields['name']=line;break
    for line in lines:
        normalized=line.casefold().rstrip(':')
        match=next((key for key,labels in HEADINGS.items() if normalized in labels),None)
        if match:
            section=match;continue
        if section:sections[section].append(line)
    skills=[]
    for line in sections['skills']:
        content=line.split(':',1)[-1]
        skills.extend(v.strip(' .;') for v in re.split(r'[,;•]',content) if v.strip(' .;'))
    skills=list(dict.fromkeys(s for s in skills if 0<len(s)<=80))[:30]
    if skills:fields['skills']=', '.join(skills)
    for section,key in [('education','education_notes'),('experience','experience_notes')]:
        if sections[section]:fields[key]='\n'.join(sections[section])
    projects=[]
    for line in sections['projects']:
        bullet=bool(re.match(r'^[•●▪\-]',line))
        title=re.split(r'\s*[|—–]\s*|'+MONTH,line,maxsplit=1,flags=re.I)[0].strip()
        new_heading=not bullet and (not projects or bool(re.search(MONTH,line,re.I)) or ('—' in line and len(title)<80))
        if new_heading:
            projects.append([title or line,[]])
            remainder=line[len(title):].strip(' —–|')
            if remainder:projects[-1][1].append(remainder)
        elif projects:projects[-1][1].append(line.lstrip('•●▪- '))
    if projects:fields['project_notes']='\n'.join(name+': '+' '.join(details) for name,details in projects)
    explicit_years=re.search(r'\b(\d+(?:\.\d+)?)\+?\s+years?\s+(?:of\s+)?(?:professional\s+)?experience\b',text,re.I)
    if explicit_years and float(explicit_years.group(1))<=60:
        fields['experience_years']=float(explicit_years.group(1))
    # Target role and preferred locations are preferences, not facts inferred from an address or degree.
    return {'profile_fields':fields,'verified':False,
            'review_required':['Confirm extracted facts','Set target role and preferred locations',
                               'Confirm experience duration; internship dates are not automatically totaled']}
def github_profile_from_pdf(path):
    """Read a unique profile URL from the résumé's clickable links."""
    import re
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    profiles = set()
    try:
        with path.open('rb') as file:
            reader = PdfReader(file)
            if reader.is_encrypted or len(reader.pages) > 20:
                return None
            for page in reader.pages:
                for reference in page.get('/Annots', []):
                    action = reference.get_object().get('/A')
                    url = str(action.get_object().get('/URI', '')) if action else ''
                    match = re.fullmatch(r'https://github\.com/([a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?)/?', url, re.I)
                    if match:
                        profiles.add('https://github.com/' + match[1].casefold())
    except (OSError, PyPdfError, ValueError, TypeError):
        return None
    return next(iter(profiles)) if len(profiles) == 1 else None
