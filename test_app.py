"""Run with:  python -m pytest"""
import io
import re
from datetime import timedelta

import pytest

from app import create_app, socketio
from app.models import Interview, InterviewQuestion, Notification, RecordingConsent, User, db, now
from app.services import ai_service, assessment_service
from config import TestConfig

PW = "Demo@1234"


@pytest.fixture
def app():
    app = create_app(TestConfig)
    from app.routes import auth
    auth._failures.clear()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def login(app, email, password=PW):
    c = app.test_client()
    r = c.post("/login", data={"email": email, "password": password})
    assert r.status_code == 302, email
    return c


@pytest.fixture
def admin(app):
    return login(app, "admin@nlogic.com")


@pytest.fixture
def lead(app):
    return login(app, "interviewer@nlogic.com")


@pytest.fixture
def richard(app):
    return login(app, "candidate@nlogic.com")


ANSWER = "First, I research the users because their problem comes first. For example, in my project we built a wireframe, tested the prototype and improved it. As a result, handoff was quick."


def test_registration(app):
    c = app.test_client()
    form = {"name": "New Person", "email": "new@example.com", "role": "candidate", "password": "Passw0rd1", "again": "Passw0rd1"}
    assert c.post("/register", data={**form, "again": "x"}).status_code == 400
    assert c.post("/register", data={**form, "role": "admin"}).status_code == 400
    assert c.post("/register", data=form).status_code == 302
    assert c.get("/candidate").status_code == 200
    assert app.test_client().post("/register", data=form).status_code == 400


def test_interviewer_needs_approval(app, admin):
    c = app.test_client()
    form = {"name": "New Lead", "email": "lead2@example.com", "role": "interviewer", "password": "Passw0rd1", "again": "Passw0rd1"}
    assert c.post("/register", data=form).status_code == 302
    assert c.post("/login", data={"email": form["email"], "password": form["password"]}).status_code == 401
    with app.app_context():
        uid = User.query.filter_by(email=form["email"]).one().id
    admin.post(f"/people/{uid}/toggle")
    login(app, form["email"], form["password"])


def test_login_failures_are_limited(app):
    c = app.test_client()
    codes = [c.post("/login", data={"email": "admin@nlogic.com", "password": "no"}).status_code for _ in range(7)]
    assert codes[0] == 401 and codes[-1] == 429


@pytest.mark.parametrize("who,ok,no", [
    ("admin@nlogic.com", ["/admin", "/candidates", "/candidates/new", "/candidates/1", "/candidates/1/edit", "/interviews", "/interviews/new", "/interviews/1", "/interviews/1/edit", "/interviews/2/assessment", "/talent", "/insights", "/insights?demo=0", "/reports", "/reports/2", "/assistant", "/settings", "/faq", "/notifications"], ["/candidate", "/practice", "/interviewer"]),
    ("interviewer@nlogic.com", ["/interviewer", "/interviews", "/interviews/new", "/interviews/1", "/candidates", "/candidates/1", "/talent", "/talent?only=shortlist", "/insights", "/reports", "/assistant", "/settings"], ["/admin", "/candidates/new", "/candidates/1/edit", "/interviews/3", "/reports/3", "/candidate"]),
    ("candidate@nlogic.com", ["/candidate", "/interviews", "/interviews/1", "/practice", "/reports", "/reports/2", "/settings", "/faq"], ["/admin", "/interviewer", "/candidates", "/insights", "/assistant", "/interviews/3", "/reports/3", "/interviews/2/assessment"]),
])
def test_pages_and_permissions(app, who, ok, no):
    c = login(app, who)
    for path in ok:
        assert c.get(path).status_code == 200, path
    for path in no:
        assert c.get(path).status_code == 403, path
    assert c.get("/nothing-here").status_code == 404


def test_signed_out_people_are_sent_to_login(app):
    c = app.test_client()
    for path in ("/admin", "/interviews/1", "/reports/2/pdf", "/settings"):
        assert "/login" in c.get(path).headers["Location"]


def test_every_link_works(app):
    """Follow every internal link each role can see."""
    for who in ("admin@nlogic.com", "interviewer@nlogic.com", "candidate@nlogic.com"):
        c, seen, todo = login(app, who), set(), ["/"]
        while todo:
            path = todo.pop()
            if path in seen:
                continue
            seen.add(path)
            r = c.get(path, follow_redirects=True)
            assert r.status_code == 200, (who, path, r.status_code)
            if "text/html" in r.content_type:
                todo += [x.replace("&amp;", "&").split("#")[0] for x in re.findall(r'href="(/[^"]*)"', r.text) if not x.startswith("/static")]
        assert len(seen) > 10


def form(app, **changes):
    with app.app_context():
        when = now() + timedelta(days=9)
    return {"candidate_id": 2, "interviewer_id": 1, "job_title": "Python Developer", "category": "Technical", "level": "Junior",
            "date": when.strftime("%Y-%m-%d"), "time": "10:00", "duration": 30, "generate": "1", **changes}


def test_scheduling(app, admin, lead):
    r = lead.post("/interviews/new", data=form(app))
    assert r.status_code == 302
    iid = int(r.headers["Location"].rsplit("/", 1)[1])
    with app.app_context():
        i = db.session.get(Interview, iid)
        assert i.status == "Scheduled" and len(i.questions) == 5 and {q.source for q in i.questions} == {"bank"}
        assert Notification.query.filter_by(user_id=i.candidate.user_id).count()
    assert lead.post("/interviews/new", data=form(app, time="10:15")).status_code == 400  # clash
    assert lead.post("/interviews/new", data=form(app, date="2020-01-01")).status_code == 400
    assert lead.post(f"/interviews/{iid}/edit", data=form(app, time="12:00")).status_code == 302
    assert lead.post(f"/interviews/{iid}/delete").status_code == 403
    lead.post(f"/interviews/{iid}/cancel")
    with app.app_context():
        assert db.session.get(Interview, iid).status == "Cancelled"
    admin.post(f"/interviews/{iid}/delete")
    with app.app_context():
        assert db.session.get(Interview, iid) is None and not InterviewQuestion.query.filter_by(interview_id=iid).count()


def test_live_interview_from_question_to_pdf(app, lead, richard):
    state = lead.get("/api/interviews/1/state").json
    assert state["scores"]["state"] == "sample"
    first, second = state["questions"][0]["id"], state["questions"][1]["id"]
    assert "questions" not in richard.get("/api/interviews/1/state").json  # candidates can't see what's coming
    assert richard.post(f"/api/interviews/1/questions/{first}/answer", json={"text": ANSWER}).status_code == 409  # not asked yet
    assert richard.post(f"/api/interviews/1/questions/{first}/ask", json={}).status_code == 403
    assert lead.post(f"/api/interviews/1/questions/{first}/ask", json={}).json["ok"]
    assert richard.get("/api/interviews/1/state").json["current"]["id"] == first
    assert richard.post(f"/api/interviews/1/questions/{first}/answer", json={"text": "no"}).status_code == 400
    assert richard.post(f"/api/interviews/1/questions/{first}/answer", json={"text": ANSWER, "seconds": 20, "spoken": True}).json["ok"]
    assert richard.post(f"/api/interviews/1/questions/{first}/answer", json={"text": ANSWER}).status_code == 409
    state = lead.get("/api/interviews/1/state").json
    assert state["scores"]["state"] == "rules" and state["questions"][0]["score"] > 50
    assert lead.post(f"/api/interviews/1/questions/{first}/followup", json={}).json["ok"]
    assert lead.post(f"/api/interviews/1/questions/{second}/answer", json={"text": "UI is the look and UX is the whole experience."}).json["ok"]
    assert lead.get("/api/interviews/1/state").json["questions"][-1]["follow"]
    assert richard.post("/api/interviews/1/end", json={}).status_code == 403
    assert lead.post("/api/interviews/1/end", json={}).json["url"] == "/reports/1"
    page = richard.get("/reports/1").text
    assert "built-in rules, not by AI" in page and "Demonstration data" in page
    pdf = richard.get("/reports/1/pdf")
    assert pdf.data.startswith(b"%PDF") and "attachment" in pdf.headers["Content-Disposition"]
    assert lead.post(f"/api/interviews/1/questions/{first}/ask", json={}).status_code == 409


def test_interview_without_answers_has_no_scores(app, lead):
    lead.post("/api/interviews/1/end", json={})
    assert "no scores" in lead.get("/reports/1").text and lead.get("/reports/1/pdf").data.startswith(b"%PDF")


def test_practice(app, richard):
    r = richard.post("/practice", data={"role": "Python Developer", "level": "Fresher", "category": "Technical", "count": 3})
    path = r.headers["Location"]
    iid = int(path.rsplit("/", 1)[1])
    with app.app_context():
        q = db.session.get(Interview, iid).questions[0].id
    r = richard.post(f"/api/practice/{iid}/answer", json={"question": q, "text": ANSWER}).json
    assert r["ok"] and len(r["scores"]) == 6 and all(s["why"] for s in r["scores"]) and r["method"] == "rules"
    richard.post(f"/practice/{iid}/finish")
    assert richard.get(f"/reports/{iid}").status_code == 200
    assert login(app, "meera@example.com").get(f"/reports/{iid}").status_code == 403
    assert login(app, "interviewer@nlogic.com").get(f"/reports/{iid}").status_code == 403


def test_better_answers_score_higher():
    keys = ["mutable", "immutable", "list", "tuple"]
    q = "What is the difference between a list and a tuple?"
    good = assessment_service.rule_scores(q, keys, "A list is mutable, so its items can change, while a tuple is immutable. For example, I use a tuple for fixed coordinates because it is safer and can be a dictionary key. As a result, bugs are reduced.")
    weak = assessment_service.rule_scores(q, keys, "Um maybe they are basically the same thing I guess, not sure about it.")
    short = assessment_service.rule_scores(q, keys, "I don't know")
    for k in good["scores"]:
        assert 0 <= short["scores"][k] <= weak["scores"][k] <= good["scores"][k] <= 100, k


def test_ai_results_are_used_checked_and_labelled(app, lead, monkeypatch):
    fields = list(assessment_service.CRITERIA) + ["closing"]
    replies = {"score": {"scores": {k: 140 if k == "technical" else 70 for k in fields}, "reasons": {k: "Because." for k in fields}, "qualities": {k: 60 for k in assessment_service.QUALITIES}, "feedback": "Good."},
               "write": {"questions": [{"text": "What is a wireframe?", "keywords": ["layout"]}]}}
    fake = lambda prompt: replies["write"] if "write interview questions" in prompt else replies["score"]
    monkeypatch.setattr(ai_service, "ask_json", fake)
    monkeypatch.setattr(assessment_service, "ask_json", fake)
    assert lead.post("/api/assistant/generate", json={"role": "Designer", "level": "Junior", "category": "Technical", "count": 1}).json["source"] == "ai"
    first = lead.get("/api/interviews/1/state").json["questions"][0]["id"]
    lead.post(f"/api/interviews/1/questions/{first}/answer", json={"text": ANSWER})
    s = lead.get("/api/interviews/1/state").json["scores"]
    assert s["state"] == "ai" and s["averages"]["technical"] == 100
    replies["score"] = {"scores": {}}  # a broken reply falls back to the rules
    second = lead.get("/api/interviews/1/state").json["questions"][1]["id"]
    lead.post(f"/api/interviews/1/questions/{second}/answer", json={"text": ANSWER})
    assert lead.get("/api/interviews/1/state").json["scores"]["state"] == "mixed"


def test_weights_change_new_scores(app, admin, lead):
    data = dict.fromkeys(assessment_service.CRITERIA, 0)
    assert "at least one" in admin.post("/settings/weights/overall", data=data, follow_redirects=True).text
    admin.post("/settings/weights/overall", data={**data, "technical": 100})
    first = lead.get("/api/interviews/1/state").json["questions"][0]["id"]
    lead.post(f"/api/interviews/1/questions/{first}/answer", json={"text": ANSWER})
    s = lead.get("/api/interviews/1/state").json["scores"]
    assert s["overall"] == s["averages"]["technical"]
    assert lead.post("/settings/weights/overall", data=data).status_code == 403


def test_uploads_are_checked(app, richard):
    base = {"name": "Richard Gomez", "experience": 3}
    r = richard.post("/settings/profile", data={**base, "avatar": (io.BytesIO(b"<script>"), "a.png"), "resume": (io.BytesIO(b"MZ"), "r.pdf")}, follow_redirects=True).text
    assert "PNG, JPG or WebP picture" in r and "must be a PDF" in r
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (50, 50), "purple").save(b, "PNG")
    b.seek(0)
    richard.post("/settings/profile", data={**base, "avatar": (b, "a.png"), "resume": (io.BytesIO(b"%PDF-1.4\n%%EOF"), "r.pdf")})
    with app.app_context():
        u = User.query.filter_by(email="candidate@nlogic.com").one()
        uid, cid = u.id, u.candidate.id
    assert richard.get(f"/files/avatar/{uid}").mimetype == "image/jpeg"
    assert richard.get(f"/files/resume/{cid}").status_code == 200
    assert login(app, "meera@example.com").get(f"/files/resume/{cid}").status_code == 403


def test_password_reset(app, admin):
    app.test_client().post("/forgot", data={"email": "meera@example.com"})
    with app.app_context():
        uid = User.query.filter_by(email="meera@example.com").one().id
    link = re.search(r'value="http://localhost(/reset/[^"]+)"', admin.post(f"/people/{uid}/reset").text).group(1)
    c = app.test_client()
    assert c.post(link, data={"password": "NewPass123", "again": "NewPass123"}).status_code == 302
    login(app, "meera@example.com", "NewPass123")
    assert "/forgot" in c.get(link).headers["Location"]  # works once


def test_candidate_records(app, admin):
    r = admin.post("/candidates/new", data={"name": "Asha Rao", "email": "asha@example.com", "password": "Passw0rd1", "experience": 1})
    path = r.headers["Location"]
    admin.post(path + "/edit", data={"name": "Asha K Rao", "experience": 2})
    assert "Asha K Rao" in admin.get("/candidates?q=asha").text
    admin.post(path + "/delete")
    assert admin.get(path).status_code == 404


def test_forms_need_a_csrf_token():
    class Strict(TestConfig):
        WTF_CSRF_ENABLED = True
    app = create_app(Strict)
    assert app.test_client().post("/login", data={"email": "admin@nlogic.com", "password": PW}).status_code == 400
    with app.app_context():
        db.session.remove()
        db.drop_all()


def names(client):
    return [e["name"] for e in client.get_received()]


def test_room_chat_and_recording_consent(app, lead, richard):
    outsider = socketio.test_client(app, flask_test_client=login(app, "meera@example.com"))
    outsider.emit("join", {"interview": 1})
    assert names(outsider) == ["refused"]
    assert not socketio.test_client(app, flask_test_client=app.test_client()).is_connected()
    a = socketio.test_client(app, flask_test_client=lead)
    b = socketio.test_client(app, flask_test_client=richard)
    a.emit("join", {"interview": 1, "mic": True, "cam": True})
    joined = a.get_received()[0]["args"][0]
    b.emit("join", {"interview": 1, "mic": True, "cam": False})
    others = b.get_received()[0]["args"][0]["others"]
    assert [p["name"] for p in others] == ["Ananya Rao"]
    a.get_received()
    b.emit("signal", {"to": joined["sid"], "data": {"x": 1}})
    assert a.get_received()[0]["args"][0]["data"] == {"x": 1}
    b.emit("chat", {"text": "  Hello <b>there</b> "})
    assert a.get_received()[0]["args"][0]["text"] == "Hello <b>there</b>"
    b.emit("record", {"on": True})  # candidates can't start a recording
    assert "consent" not in names(a)
    a.emit("record", {"on": True})
    assert "consent" in names(b) and "recording" not in names(a)
    b.emit("consent", {"yes": False})
    assert a.get_received()[-1]["args"][0]["on"] is False
    a.emit("record", {"on": True})
    b.get_received()
    b.emit("consent", {"yes": True})
    assert a.get_received()[-1]["args"][0]["on"] is True
    b.disconnect()
    got = names(a)
    assert "departed" in got
    with app.app_context():
        assert RecordingConsent.query.count() == 4
    a.disconnect()
