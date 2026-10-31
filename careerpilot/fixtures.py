from .contracts import Job


def fixture_jobs(source: str) -> list[Job]:
    rows = [
        ("atlas-python", "Python Backend Intern", "Atlas Labs", "Remote", ["Python", "SQL", "Git"], 0),
        ("orbit-flutter", "Flutter Developer Intern", "Orbit Studio", "Bengaluru", ["Flutter", "Dart", "Git"], 0),
        ("cedar-backend", "Junior Backend Engineer", "Cedar Systems", "Remote", ["Python", "FastAPI", "SQL"], 0),
        ("north-senior", "Senior Backend Engineer", "Northstar", "Remote", ["Python", "Kubernetes", "AWS"], 5),
        ("prism-data", "Data Engineering Intern", "Prism Data", "Hyderabad", ["Python", "SQL", "Pandas"], 0),
        ("pixel-web", "Frontend Intern", "Pixel Works", "Remote", ["JavaScript", "React", "CSS"], 0),
        ("forge-platform", "Platform Engineer", "Forge Cloud", "London", ["Go", "Docker", "Linux"], 2),
        ("atlas-python", "Python Backend Intern", "Atlas Labs", "Remote", ["Python", "SQL", "Git"], 0),
    ]
    subset = rows[:4] if source == "board_a" else rows[4:]
    return [Job(id=i, title=t, company=c, location=l, skills=s, min_experience=e,
                description=f"Synthetic evaluation listing. Build software with {', '.join(s)}.",
                source=source, url=f"https://example.invalid/jobs/{i}") for i,t,c,l,s,e in subset]
