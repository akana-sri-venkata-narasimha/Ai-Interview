"""Database tables and their relationships."""
import json
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flask import current_app
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.types import TypeDecorator
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

ROLES = ("admin", "interviewer", "candidate")
STATUSES = ("Scheduled", "In Progress", "Completed", "Cancelled")
CATEGORIES = ("Technical", "HR", "Behavioral", "Communication", "Problem-Solving")
LEVELS = ("Fresher", "Junior", "Mid-level", "Senior")


def now():
    """Current time in the app's time zone, stored without an offset."""
    return datetime.now(ZoneInfo(current_app.config["APP_TIMEZONE"])).replace(tzinfo=None, microsecond=0)


class JSONText(TypeDecorator):
    impl = db.Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return json.dumps(value) if value is not None else None

    def process_result_value(self, value, dialect):
        return json.loads(value) if value else None


class User(db.Model, UserMixin):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    phone = db.Column(db.String(20), default="")
    avatar = db.Column(db.String(80))
    active = db.Column(db.Boolean, default=True, nullable=False)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=now)

    candidate = db.relationship("Candidate", back_populates="user", uselist=False, cascade="all, delete-orphan")
    interviewer = db.relationship("Interviewer", back_populates="user", uselist=False, cascade="all, delete-orphan")
    notifications = db.relationship("Notification", back_populates="user", cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def initials(self):
        parts = self.name.split()
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper() if parts else "?"

    @property
    def is_staff(self):
        return self.role in ("admin", "interviewer")


class Candidate(db.Model):
    __tablename__ = "candidates"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    designation = db.Column(db.String(100), default="")
    skills = db.Column(db.String(400), default="")
    experience = db.Column(db.Integer, default=0)
    bio = db.Column(db.Text, default="")
    resume = db.Column(db.String(80))
    shortlisted = db.Column(db.Boolean, default=False, nullable=False)
    user = db.relationship("User", back_populates="candidate")
    interviews = db.relationship("Interview", back_populates="candidate", cascade="all, delete-orphan")

    @property
    def skill_list(self):
        return [s.strip() for s in (self.skills or "").split(",") if s.strip()]


class Interviewer(db.Model):
    __tablename__ = "interviewers"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    title = db.Column(db.String(100), default="")
    department = db.Column(db.String(100), default="")
    user = db.relationship("User", back_populates="interviewer")
    interviews = db.relationship("Interview", back_populates="interviewer")


# Extra people an interviewer has added to a call
guests = db.Table(
    "interview_guests",
    db.Column("interview_id", db.ForeignKey("interviews.id", ondelete="CASCADE"), primary_key=True),
    db.Column("user_id", db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
)


class Interview(db.Model):
    __tablename__ = "interviews"
    id = db.Column(db.Integer, primary_key=True)
    room = db.Column(db.String(32), unique=True, nullable=False, default=lambda: secrets.token_urlsafe(16))
    job_title = db.Column(db.String(120), nullable=False)
    company = db.Column(db.String(120), default="")
    category = db.Column(db.String(30), nullable=False, default="Technical")
    level = db.Column(db.String(20), nullable=False, default="Junior")
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    interviewer_id = db.Column(db.Integer, db.ForeignKey("interviewers.id", ondelete="SET NULL"), index=True)
    scheduled_at = db.Column(db.DateTime, nullable=False)
    duration = db.Column(db.Integer, nullable=False, default=30)
    status = db.Column(db.String(20), nullable=False, default="Scheduled", index=True)
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)
    current_question_id = db.Column(db.Integer)
    is_mock = db.Column(db.Boolean, default=False, nullable=False)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=now)

    candidate = db.relationship("Candidate", back_populates="interviews")
    interviewer = db.relationship("Interviewer", back_populates="interviews")
    guests = db.relationship("User", secondary=guests)
    questions = db.relationship("InterviewQuestion", back_populates="interview", cascade="all, delete-orphan",
                                order_by="InterviewQuestion.position")
    messages = db.relationship("ChatMessage", back_populates="interview", cascade="all, delete-orphan",
                               order_by="ChatMessage.id")
    consents = db.relationship("RecordingConsent", cascade="all, delete-orphan")
    report = db.relationship("FeedbackReport", back_populates="interview", uselist=False, cascade="all, delete-orphan")

    @property
    def ends_at(self):
        return self.scheduled_at + timedelta(minutes=self.duration)

    @property
    def scores(self):
        return [q.answer.score for q in self.questions if q.answer and q.answer.score]

    @property
    def open(self):
        return self.status in ("Scheduled", "In Progress")


class InterviewQuestion(db.Model):
    __tablename__ = "interview_questions"
    id = db.Column(db.Integer, primary_key=True)
    interview_id = db.Column(db.Integer, db.ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("interview_questions.id", ondelete="SET NULL"))
    position = db.Column(db.Integer, nullable=False, default=0)
    text = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(30), default="Technical")
    keywords = db.Column(JSONText)
    source = db.Column(db.String(10), default="manual")  # ai, bank or manual
    asked_at = db.Column(db.DateTime)
    interview = db.relationship("Interview", back_populates="questions")
    answer = db.relationship("InterviewAnswer", back_populates="question", uselist=False, cascade="all, delete-orphan")


class InterviewAnswer(db.Model):
    __tablename__ = "interview_answers"
    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("interview_questions.id", ondelete="CASCADE"), unique=True, nullable=False)
    text = db.Column(db.Text, nullable=False)
    mode = db.Column(db.String(10), default="typed")  # typed, spoken or notes
    seconds = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=now)
    question = db.relationship("InterviewQuestion", back_populates="answer")
    score = db.relationship("InterviewScore", back_populates="answer", uselist=False, cascade="all, delete-orphan")


class InterviewScore(db.Model):
    """Rubric scores for one answer, each from 0 to 100, with the reason for each."""
    __tablename__ = "interview_scores"
    id = db.Column(db.Integer, primary_key=True)
    answer_id = db.Column(db.Integer, db.ForeignKey("interview_answers.id", ondelete="CASCADE"), unique=True, nullable=False)
    technical = db.Column(db.Float)
    communication = db.Column(db.Float)
    confidence = db.Column(db.Float)
    problem_solving = db.Column(db.Float)
    relevance = db.Column(db.Float)
    presentation = db.Column(db.Float)
    closing = db.Column(db.Float)
    overall = db.Column(db.Float)
    reasons = db.Column(JSONText)
    qualities = db.Column(JSONText)  # radar chart: evidence found in the answer
    feedback = db.Column(db.Text, default="")
    method = db.Column(db.String(10), nullable=False)  # ai or rules
    answer = db.relationship("InterviewAnswer", back_populates="score")


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"
    id = db.Column(db.Integer, primary_key=True)
    interview_id = db.Column(db.Integer, db.ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    text = db.Column(db.String(1000), nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    interview = db.relationship("Interview", back_populates="messages")
    user = db.relationship("User")

    def as_dict(self):
        return {"id": self.id, "user_id": self.user_id, "name": self.user.name if self.user else "Former user",
                "initials": self.user.initials if self.user else "?", "text": self.text,
                "time": self.created_at.strftime("%I:%M %p").lstrip("0")}


class RecordingConsent(db.Model):
    __tablename__ = "recording_consents"
    id = db.Column(db.Integer, primary_key=True)
    interview_id = db.Column(db.Integer, db.ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    granted = db.Column(db.Boolean, nullable=False)
    created_at = db.Column(db.DateTime, default=now)


class FeedbackReport(db.Model):
    __tablename__ = "feedback_reports"
    id = db.Column(db.Integer, primary_key=True)
    interview_id = db.Column(db.Integer, db.ForeignKey("interviews.id", ondelete="CASCADE"), unique=True, nullable=False)
    overall = db.Column(db.Float)
    averages = db.Column(JSONText)
    workmap = db.Column(JSONText)
    qualities = db.Column(JSONText)
    summary = db.Column(db.Text, default="")
    strengths = db.Column(JSONText)
    weaknesses = db.Column(JSONText)
    improvements = db.Column(JSONText)
    topics = db.Column(JSONText)
    method = db.Column(db.String(10), nullable=False, default="rules")  # who wrote the summary
    created_at = db.Column(db.DateTime, default=now)
    interview = db.relationship("Interview", back_populates="report")


class Notification(db.Model):
    __tablename__ = "notifications"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    text = db.Column(db.String(300), nullable=False)
    link = db.Column(db.String(200), default="")
    read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    user = db.relationship("User", back_populates="notifications")


class Setting(db.Model):
    __tablename__ = "settings"
    key = db.Column(db.String(50), primary_key=True)
    value = db.Column(JSONText)


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(connection, _record):
    if connection.__class__.__module__.startswith("sqlite3"):
        connection.execute("PRAGMA foreign_keys=ON")
