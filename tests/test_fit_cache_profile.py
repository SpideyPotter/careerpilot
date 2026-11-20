from careerpilot.fit_cache import ranking_profile


def test_contact_email_change_keeps_cached_fit_but_skills_do_not():
    old = {'name': 'A', 'email': 'a@college.test', 'role': 'SWE Intern', 'skills': ['Go'], 'locations': ['Bengaluru']}
    assert ranking_profile(old) == ranking_profile({**old, 'email': 'a@gmail.test'})
    assert ranking_profile(old) != ranking_profile({**old, 'skills': ['Go', 'Rust']})
