from careerpilot.resume_parser import prefill_resume


def test_resume_prefills_evidence_without_inventing_preferences_or_duration():
    result=prefill_resume('''Alex Morgan
alex@example.test
Academic Qualifications
2027 B.Tech CSE Example University
Skills
Programming Languages: Python, JavaScript
Frameworks: React, Node.js
Projects
Study App — Personalized practice Jan 2026 – May 2026
Python, React
• Built a study application.
Robot Car Sep 2025 – Dec 2025
• Built a vision pipeline.
Experience
Developer Intern May 2025 – Jul 2025
• Wrote tests.
Achievements
Scholarship
''')
    fields=result['profile_fields']
    assert fields['name']=='Alex Morgan' and fields['email']=='alex@example.test'
    assert fields['skills']=='Python, JavaScript, React, Node.js'
    assert 'Study App:' in fields['project_notes'] and 'Robot Car:' in fields['project_notes']
    assert 'B.Tech' in fields['education_notes'] and 'Wrote tests' in fields['experience_notes']
    assert 'role' not in fields and 'locations' not in fields and 'experience_years' not in fields
    assert result['verified'] is False


def test_explicit_experience_is_extracted_but_not_confirmed():
    result=prefill_resume('Alex Morgan\nDeveloper with 2 years of experience\nSkills\nPython, SQL')
    assert result['profile_fields']['experience_years']==2.0
    assert result['verified'] is False


def test_empty_or_unreadable_resume_does_not_fabricate_data():
    assert prefill_resume('')['profile_fields']=={}
