"""Create an admin account:  python create_admin.py"""
from getpass import getpass

from app import create_app
from app.models import User, db
from app.routes.common import EMAIL, password_problem

app = create_app()
with app.app_context():
    name, email = input("Full name: ").strip(), input("Email: ").strip().lower()
    password = getpass("Password (hidden while you type): ")
    problem = ("Enter a name." if len(name) < 2 else "Enter a valid email address." if not EMAIL.match(email)
               else "This email already has an account." if User.query.filter_by(email=email).first() else password_problem(password))
    if problem:
        raise SystemExit(problem)
    user = User(name=name, email=email, role="admin")
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    print(f"Admin account created for {email}.")
