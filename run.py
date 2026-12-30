"""Start InterviewAI:  python run.py"""
import os

from app import create_app, socketio

app = create_app()

if __name__ == "__main__":
    host, port = os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "5000"))
    print(f"\n  InterviewAI is running at http://{'localhost' if host == '127.0.0.1' else host}:{port}\n  Press Ctrl+C to stop.\n")
    socketio.run(app, host=host, port=port, allow_unsafe_werkzeug=True)
