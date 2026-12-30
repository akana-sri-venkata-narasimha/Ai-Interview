"""Sample data for the first run. Everything created here is marked as demonstration data."""
from datetime import timedelta

from .models import Candidate, ChatMessage, Interview, InterviewAnswer, InterviewQuestion, Interviewer, Notification, User, db, now
from .services.assessment_service import assess
from .services.question_bank import pick
from .services.report_service import build_report

PASSWORD = "Demo@1234"  # development only, see README

PEOPLE = [
    ("Richard Gomez", "candidate@nlogic.com", "UI/UX Designer", "Figma, User research, Prototyping", 3),
    ("Meera Nair", "meera@example.com", "Python Developer", "Python, Flask, SQL", 2),
    ("Arjun Reddy", "arjun@example.com", "Data Analyst", "SQL, Excel, Power BI", 1),
    ("Sara Thomas", "sara@example.com", "Web Developer", "JavaScript, React, CSS", 4),
    ("Vikram Shetty", "vikram@example.com", "Java Developer", "Java, Spring Boot, MySQL", 5),
    ("Fatima Khan", "fatima@example.com", "Machine Learning Engineer", "Python, PyTorch, SQL", 2),
]
STRONG = ("First, I start from the problem and the people it affects. For example, in my last project our team had to improve a slow process, so I compared the options, "
          "tested two of them and measured the result. We discussed the trade-offs together because each choice changed the {a} and the {b}. I also paid attention to {c} and {d}, "
          "and documented the steps so colleagues could review them. As a result, the work was completed on time and the client was happy with the quality.")
MIDDLE = ("I would look at the {a} first, and then the {b}. In my project I used this when we had a problem with the {c}. I tested it and the result improved, "
          "but maybe I should have planned it better with the team.")
WEAK = "I think it is about the {a}. I am not sure about the rest, maybe the {b}. Actually I have not used it much in a project."


def _user(name, email, role, **extra):
    user = User(name=name, email=email, role=role, is_demo=True, **extra)
    user.set_password(PASSWORD)
    db.session.add(user)
    return user


def first_run(demo):
    if not demo or User.query.first():
        return
    admin = _user("NLOGIC Admin", "admin@nlogic.com", "admin")
    lead = _user("Ananya Rao", "interviewer@nlogic.com", "interviewer", interviewer=Interviewer(title="Hiring Lead", department="Design"))
    second = _user("Karthik Menon", "karthik@example.com", "interviewer", interviewer=Interviewer(title="Engineering Manager", department="Engineering"))
    people = [_user(n, e, "candidate", candidate=Candidate(designation=d, skills=s, experience=x, bio=f"{d} with {x} year{'s' * (x != 1)} of experience."))
              for n, e, d, s, x in PEOPLE]
    db.session.commit()

    today = now().replace(second=0)
    # Richard's interview is open straight away, so the live room can be tried on the first run
    live = Interview(job_title="UI/UX Designer", company="NLOGIC", category="Technical", level="Mid-level", candidate=people[0].candidate,
                     interviewer=lead.interviewer, scheduled_at=today + timedelta(minutes=30), duration=45, is_demo=True)
    db.session.add(live)
    for n, (q, k) in enumerate(pick("UI/UX Designer", "Technical", 5), 1):
        db.session.add(InterviewQuestion(interview=live, position=n, text=q, keywords=k, source="bank"))
    for user, text in ((lead, "Hello Richard, welcome. We will begin in a few minutes."), (people[0], "Good morning. Thank you, I'm ready.")):
        db.session.add(ChatMessage(interview=live, user_id=user.id, text=text))

    past = [(0, "HR", lead, 74, STRONG), (1, "Technical", second, 96, STRONG), (1, "HR", lead, 60, MIDDLE), (2, "Technical", second, 66, MIDDLE), (2, "HR", lead, 38, STRONG),
            (3, "Technical", second, 45, STRONG), (3, "Behavioral", lead, 33, MIDDLE), (4, "Technical", second, 24, WEAK), (5, "Technical", second, 12, STRONG), (5, "Problem-Solving", lead, 5, MIDDLE)]
    for index, category, who, days, style in past:
        start = (today - timedelta(days=days)).replace(hour=11, minute=0)
        role = PEOPLE[index][2]
        i = Interview(job_title=role, company="NLOGIC", category=category, level="Junior", candidate=people[index].candidate, interviewer=who.interviewer,
                      scheduled_at=start, started_at=start, ended_at=start + timedelta(minutes=32), duration=30, status="Completed", is_demo=True, created_at=start - timedelta(days=3))
        db.session.add(i)
        for n, (q, k) in enumerate(pick(role, category, 4), 1):
            text = (style if n != 3 else MIDDLE).format(a=k[0], b=k[1], c=k[2], d=k[3])
            question = InterviewQuestion(interview=i, position=n, text=q, keywords=k, source="bank", category=category, asked_at=start)
            answer = InterviewAnswer(question=question, text=text, created_at=start)
            db.session.add(answer)
            db.session.flush()
            assess(answer, allow_ai=False)
        build_report(i, allow_ai=False).created_at = i.ended_at
    for index, category, who, days, status in ((1, "Behavioral", lead, 1, "Scheduled"), (3, "HR", lead, 3, "Scheduled"), (4, "HR", second, 2, "Scheduled"), (4, "Behavioral", second, -8, "Cancelled")):
        db.session.add(Interview(job_title=PEOPLE[index][2], company="NLOGIC", category=category, level="Junior", candidate=people[index].candidate, interviewer=who.interviewer,
                                 scheduled_at=(today + timedelta(days=days)).replace(hour=15, minute=0), duration=30, status=status, is_demo=True))
    db.session.add(Notification(user_id=admin.id, text="Welcome to InterviewAI. The people and interviews you see are demonstration data."))
    db.session.add(Notification(user_id=people[0].id, text="Your UI/UX Designer interview is scheduled for today."))
    db.session.commit()
