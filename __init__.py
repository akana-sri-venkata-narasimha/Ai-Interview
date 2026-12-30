"""Application factory."""
import os
import re
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request
from flask_login import LoginManager, current_user
from flask_socketio import SocketIO
from flask_wtf.csrf import CSRFError, CSRFProtect
from markupsafe import Markup

from config import Config

from .models import Notification, User, db, now

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to continue."
login_manager.login_message_category = "info"
csrf = CSRFProtect()
# "threading" needs no extra server packages, so it runs the same on Windows, macOS and Linux.
socketio = SocketIO(async_mode="threading")

ICONS = Path(__file__).parent / "static" / "icons"
_icon_cache = {}


def icon(name, size=20):
    """Inline an SVG from static/icons, so it takes the text colour."""
    if name not in _icon_cache:
        svg = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
        _icon_cache[name] = re.sub(r"^.*?<svg[^>]*>", "", svg, flags=re.S).replace("</svg>", "").strip()
    return Markup(
        f'<svg class="i" width="{int(size)}" height="{int(size)}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_icon_cache[name]}</svg>')


@login_manager.user_loader
def load_user(user_id):
    user = db.session.get(User, int(user_id))
    return user if user and user.active else None


def create_app(config=Config):
    app = Flask(__name__, instance_path=str(Path(__file__).resolve().parent.parent / "instance"))
    app.config.from_object(config)
    app.json.sort_keys = False  # keep score names in the order they are defined
    app.jinja_env.policies["json.dumps_kwargs"] = {"sort_keys": False}
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    socketio.init_app(app)

    from .routes import account, admin, ai_assistant, auth, candidate, interview, interviewer, reports
    for module in (auth, account, admin, candidate, interviewer, interview, ai_assistant, reports):
        app.register_blueprint(module.bp)
    from .sockets import register
    register(socketio)
    from .services.ai_service import ai_status

    @app.context_processor
    def helpers():
        unread = 0
        if current_user.is_authenticated:
            unread = Notification.query.filter_by(user_id=current_user.id, read=False).count()
        return {"icon": icon, "unread": unread, "ai": ai_status(), "now": now()}

    app.jinja_env.filters["day"] = lambda d: d.strftime("%d %b %Y") if d else "Not set"
    app.jinja_env.filters["clock"] = lambda d: d.strftime("%I:%M %p").lstrip("0") if d else ""
    app.jinja_env.filters["pct"] = lambda v: "Not scored" if v is None else f"{round(v)}%"

    @app.before_request
    def check_active():
        if current_user.is_authenticated and not current_user.active:
            abort(403)

    @app.after_request
    def headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                                    "style-src 'self' 'unsafe-inline'; connect-src 'self' ws: wss:; frame-ancestors 'self'; base-uri 'self'; form-action 'self'")
        response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), display-capture=(self)")
        if current_user.is_authenticated and request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    def problem(code, title, text):
        def handler(error):
            if request.path.startswith("/api/") or request.is_json:
                return jsonify(ok=False, error=text), code
            return render_template("error.html", title=title, text=text), code
        return handler

    app.register_error_handler(403, problem(403, "You can't open this page", "Your account doesn't have permission for it."))
    app.register_error_handler(404, problem(404, "Page not found", "It may have been moved or deleted."))
    app.register_error_handler(413, problem(413, "File too large", "Files can be up to 5 MB."))
    app.register_error_handler(500, problem(500, "Something went wrong", "Please try again. If it keeps happening, check the server log."))
    app.register_error_handler(CSRFError, problem(400, "This page expired", "Go back, refresh the page and try again."))

    with app.app_context():
        db.create_all()
        from .seed import first_run
        first_run(app.config["SEED_DEMO"])
    return app
