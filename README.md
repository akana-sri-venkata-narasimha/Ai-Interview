# InterviewAI

An online interview platform with live video, chat, job-specific questions, scored answers and feedback reports.
Built with Python, Flask, Socket.IO, WebRTC, SQLite and Chart.js.

## Run it on your computer

You need Python 3.10 or newer from python.org.

**Windows** (in the InterviewAI folder, open Command Prompt)

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

**macOS or Linux**

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python run.py
```

Open http://localhost:5000. The database and sample data are created the first time.

## Sample logins (development only)

| Role | Email | Password |
|---|---|---|
| Admin | admin@nlogic.com | Demo@1234 |
| Interviewer | interviewer@nlogic.com | Demo@1234 |
| Candidate (Richard Gomez) | candidate@nlogic.com | Demo@1234 |

Everything created for these logins is marked **Demo** in the app. For real use, set `SEED_DEMO=0` in `.env`, delete
`instance/interviewai.db`, and create your admin with:

```
python create_admin.py
```

## Try a live interview

1. Log in as the interviewer in Chrome, and as the candidate in another browser or a private window.
2. Both open the UI/UX Designer interview and choose **Join the call**.
3. As the interviewer, open **Questions** and choose **Ask**. Answer as the candidate, and watch the scores change.
4. Choose the red button, then **End interview**. The report opens, with a PDF download.

On one computer, some webcams can only be used by one browser at a time. Use two devices, or join from one without a camera.

## Turn on AI

1. Get a Gemini API key from Google AI Studio (https://aistudio.google.com).
2. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`.
3. Restart the app. Settings shows **Ready** for the admin.

`AI_PROVIDER=openai` works with OpenAI-compatible services. Keys stay on the server and never reach the browser.
Candidates' answers are sent to the AI provider you choose, so tell candidates about it and check the provider's data terms.

| | With AI | Without AI |
|---|---|---|
| Questions | Written for the role and level | Built-in question bank |
| Follow-ups | Based on the answer | Standard follow-ups |
| Scores | AI, using a fixed rubric | Written rules (`assessment_service.py`) |
| Report | Written by AI | Written from the scores |

Each page says which method was used. The rules count things such as expected ideas, linking words and examples. They
are useful for a demonstration and for practice, but they don't understand meaning.

## What the scores mean

- Each answer gets 0 to 100 for technical knowledge, communication, confidence, problem-solving, relevance and
  presentation, with a reason for each. An admin can change the weights in Settings.
- "AI Video Score" is the average evidence of seven qualities **in the words of the answers**.
- "Confidence" means how directly an answer is worded.
- Faces, voices and emotions are never analysed. A person should make every hiring decision.

## Put it online

- Use a host that runs a Python server all the time and supports WebSockets, such as a small virtual server. Static or
  serverless hosting isn't suitable.
- Use HTTPS. Browsers allow cameras only on https addresses or localhost. Then set `COOKIE_SECURE=1`.
- Set `HOST=0.0.0.0` and a long random `SECRET_KEY`.
- Run **one** server process, because the list of people in each room is kept in memory.
- `python run.py` uses Flask's development server. For real use, put a production server and a proxy such as Nginx in
  front of it. The Flask-SocketIO deployment guide lists the choices.

### STUN and TURN

Video goes directly between browsers. A STUN server helps them find each other, and a public one is set by default.
Strict office, college and mobile networks often need a TURN server as well, which passes the video along. Run your own
(coturn is free) or rent one, then set `TURN_URLS`, `TURN_USERNAME` and `TURN_PASSWORD` in `.env`. People in a call can
see these TURN details, so use an account made only for this.

## Recording

Recording starts only when every person in the call agrees. Each choice is saved in the database. The file is saved on
the interviewer's computer and is never uploaded. If someone new joins, recording stops.

## Forgotten passwords

No email service is set up, so a request notifies the admin. The admin creates a one-hour, one-use link in
Settings > People and sends it to the person privately.

## Tests

```
python -m pytest
```

## Project layout

```
app/routes      pages and the JSON API
app/services    AI, scoring, scheduling and reports
app/sockets     video signalling and chat
app/templates   pages
app/static      styles, scripts, icons and libraries (no internet needed)
app/models.py   database tables
instance/       database, uploads and secret key (never share this folder)
```

## Limits

- Speech to text depends on the browser. Chrome and Edge support it best. Typing always works.
- A room holds up to 6 people.
- Scores apply to typed or transcribed answers, so the candidate must send an answer or the interviewer must write it down.

Libraries: Flask (BSD), Socket.IO (MIT), Chart.js (MIT), Lucide icons (ISC), Manrope font (OFL), ReportLab (BSD).
