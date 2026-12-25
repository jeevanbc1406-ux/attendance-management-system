import os, secrets
from flask import Flask
from dotenv import load_dotenv
from sqlalchemy import URL
from models import db
from seed import seed

from storage import register
from datetime import date
from functools import wraps
import re, io, base64, csv
from flask import Response
from werkzeug.exceptions import HTTPException
from flask import (
    g,
    request,
    session,
    redirect,
    render_template,
    abort,
    flash,
    jsonify,
    send_from_directory,
)
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy.exc import IntegrityError
from models import (
    User,
    Term,
    Course,
    Mark,
    Checkin,
    Notice,
    account,
    username,
    passphrase,
)
from seed import PLAN
from notify import deliver
import qrcode
from itsdangerous import URLSafeTimedSerializer, BadData

load_dotenv()
app = Flask(__name__)
uri = "sqlite:///bit.db"
if os.getenv("BIT_STORAGE") == "mysql":
    uri = URL.create(
        "mysql+pymysql",
        username=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3307")),
        database=os.environ["MYSQL_DB"],
        query={"charset": "utf8mb4"},
    )
app.config.update(
    SECRET_KEY=os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32),
    SQLALCHEMY_DATABASE_URI=uri,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("BIT_HTTPS") == "1",
    MAX_CONTENT_LENGTH=262144,
)
db.init_app(app)


register(app)
app.cli.command("seed")(seed)


@app.before_request
def context():
    if request.endpoint in ("static", "worker"):
        return
    g.user = db.session.get(User, session["uid"]) if "uid" in session else None
    if g.user and (not g.user.active or session.get("v") != g.user.version):
        session.clear()
        g.user = None
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(24)
    if (
        request.method == "POST"
        and request.headers.get("X-CSRF-Token", request.form.get("csrf"))
        != session["csrf"]
    ):
        abort(400, "Page expired. Refresh and try again.")
    g.term = db.session.get(Term, 1)
    if not g.term:
        abort(503, "Run flask seed first.")
    g.sems = list(range(1 if g.term.parity else 2, g.term.maximum + 1, 2))
    g.today = date.today()


@app.after_request
def headers(resp):
    if request.endpoint != "static":
        resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@app.errorhandler(HTTPException)
def failure(err):
    if request.path.startswith("/api/"):
        return jsonify(error=err.description), err.code
    return err


@app.errorhandler(IntegrityError)
def duplicate(exc):
    db.session.rollback()
    return (
        "Duplicate account or subject, or another update occurred. Go back and refresh.",
        409,
    )


def only(*roles):
    def guard(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not g.user:
                if request.path.startswith("/api/"):
                    abort(401)
                return redirect("/login")
            if roles and g.user.role not in roles:
                abort(403)
            return fn(*a, **kw)

        return wrapper

    return guard


@app.get("/sw.js")
def worker():
    return send_from_directory("static", "sw.js")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(
            login=username(request.form["login"]), active=True
        ).first()
        if u and check_password_hash(u.password, request.form["password"]):
            session.clear()
            session.update(uid=u.id, v=u.version)
            return redirect("/")
        flash("Check your username and password.")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.post("/password")
@only()
def password():
    if not check_password_hash(g.user.password, request.form["current"]):
        abort(400, "Incorrect current password.")
    new = request.form["new"]
    if len(new) < 12:
        abort(400)
    g.user.password = generate_password_hash(new)
    g.user.version += 1
    db.session.commit()
    session.clear()
    return redirect("/login")


def choices():
    query = Course.query.filter(Course.sem.in_(g.sems))
    if g.user.role == "teacher":
        query = query.filter_by(teacher=g.user.id)
    if g.user.role == "student":
        query = query.filter_by(branch=g.user.branch, sem=g.user.sem)
    return query.order_by(Course.branch, Course.sem, Course.title).all()


def pick(cid):
    c = db.get_or_404(Course, cid)
    if (
        c.sem not in g.sems
        or (g.user.role == "teacher" and c.teacher != g.user.id)
        or (
            g.user.role == "student"
            and (c.branch, c.sem) != (g.user.branch, g.user.sem)
        )
    ):
        abort(403)
    return c


def number(v):
    try:
        return int(v)
    except (ValueError, TypeError):
        abort(400)


def cohort(data):
    branch, sem = data.get("branch", "CSE"), number(data.get("sem", g.sems[0]))
    if branch not in PLAN or sem not in g.sems:
        abort(400)
    return branch, sem


def roster(c):
    return (
        User.query.filter_by(branch=c.branch, sem=c.sem, role="student", active=True)
        .order_by(User.name)
        .all()
    )


def totals(marks):
    n = len(marks)
    p = sum(m.present for m in marks)
    return dict(
        total=n,
        present=p,
        pct=round(100 * p / n, 1) if n else None,
        low=bool(n and 4 * p < 3 * n),
    )


def personal():
    return [
        dict(
            title=c.title,
            **totals(Mark.query.filter_by(student=g.user.id, course=c.id).all()),
        )
        for c in choices()
    ]


@app.get("/")
@only()
def home():
    if g.user.role == "admin":
        branch, sem = cohort(request.args)
        staff = (
            User.query.filter_by(role="teacher", active=True).order_by(User.name).all()
        )
        return render_template(
            "admin.html",
            branches=PLAN,
            branch=branch,
            sem=sem,
            staff=staff,
            students=User.query.filter_by(
                role="student", branch=branch, sem=sem, active=True
            )
            .order_by(User.name)
            .all(),
            courses=Course.query.filter_by(branch=branch, sem=sem).all(),
            count=User.query.filter(User.active, User.sem.in_(g.sems)).count(),
            subjects=len(choices()),
        )
    if g.user.role == "student":
        history = (
            Mark.query.join(Course, Course.id == Mark.course)
            .filter(Mark.student == g.user.id, Course.sem.in_(g.sems))
            .order_by(Mark.day.desc())
            .all()
        )
        return render_template(
            "student.html",
            stats=personal(),
            summary=totals(history),
            history=history,
            titles={c.id: c.title for c in choices()},
        )
    courses = choices()
    c = pick(number(request.args["course"])) if request.args.get("course") else None
    day = parse_day(request.args.get("day", str(g.today)))
    return render_template(
        "teacher.html",
        courses=courses,
        c=c,
        day=day,
        rows=report(c, day) if c else [],
        notices=(
            Notice.query.filter_by(course=c.id, teacher=g.user.id)
            .order_by(Notice.id.desc())
            .limit(10)
            .all()
            if c
            else []
        ),
    )


def contacts(u, f):
    phone = f.get("phone", "").strip()
    email = f.get("email", "").strip()
    if phone and not re.fullmatch(r"\+[1-9]\d{7,14}", phone):
        abort(400, "Include the country code, e.g. +91, without spaces.")
    if email and (
        len(email) > 180 or not re.fullmatch(r"[\w.+-]+@[\w.-]+\.\w+", email)
    ):
        abort(400, "Enter a valid parent email.")
    u.phone, u.email = phone, email


def getuser(uid, role):
    return User.query.filter_by(id=number(uid), active=True, role=role).first_or_404()


@app.post("/admin/<action>")
@only("admin")
def manage(action):
    f = request.form
    if action == "switch":
        g.term.parity = 1 - g.term.parity
        db.session.commit()
        return redirect("/")
    if action == "extend":
        if g.term.maximum >= 20:
            abort(400)
        g.term.maximum += 2
        db.session.commit()
        return redirect("/")
    branch, sem = cohort(f)
    target = f"/?branch={branch}&sem={sem}"
    pw = None
    if action in ("teacher", "student"):
        name = " ".join(f["name"].split())
        if (
            not 2 <= len(name) <= 80
            or not name[0].isalpha()
            or not all(x.isalpha() or x in " .'-" for x in name)
        ):
            abort(400, "Check the name.")
        base = username(name) + (
            f".{branch.lower()}{sem}" if action == "student" else ""
        )
        if len(base) > 95:
            abort(400, "Choose a shorter name.")
        login_id = base
        i = 1
        while User.query.filter_by(login=login_id).first():
            i += 1
            login_id = f"{base}.{i}"
        pw = f.get("password") or passphrase(name)
        if len(pw) < 12:
            abort(400, "Use at least 12 characters.")
        u = account(name, action, login_id, pw)
        if action == "student":
            u.branch, u.sem = branch, sem
            contacts(u, f)
        db.session.add(u)
    elif action in ("course", "assign"):
        teacher = getuser(f["teacher"], "teacher")
        if action == "course":
            title = f["title"].strip()
            if not 1 <= len(title) <= 90:
                abort(400)
            db.session.add(
                Course(branch=branch, sem=sem, title=title, teacher=teacher.id)
            )
        else:
            c = pick(number(f["course"]))
            c.teacher = teacher.id
    elif action in ("delete", "contacts", "reset"):
        u = db.get_or_404(User, number(f["uid"]))
        if not u.active or u.role == "admin":
            abort(403)
        if action == "reset":
            pw = passphrase(u.name)
            u.password = generate_password_hash(pw)
            u.version += 1
        else:
            if u.role != "student" or (u.branch, u.sem) != (branch, sem):
                abort(403)
            if action == "contacts":
                contacts(u, f)
            else:
                u.active = False
                u.email = u.phone = None
                Checkin.query.filter_by(student=u.id).delete()
    else:
        abort(404)
    db.session.commit()
    if pw:
        return render_template("issued.html", u=u, pw=pw, target=target)
    flash("Changes saved.")
    return redirect(target)


def parse_day(s):
    try:
        d = date.fromisoformat(s)
    except (ValueError, TypeError):
        abort(400)
    if d > g.today:
        abort(400, "Choose today or an earlier date.")
    return d


def report(c, day):
    marks = {}
    for m in Mark.query.filter_by(course=c.id).all():
        marks.setdefault(m.student, []).append(m)
    rows = []
    for u in roster(c):
        history = marks.get(u.id, [])
        status = next((m.present for m in history if m.day == day), None)
        stats = totals(history)
        pct = stats["pct"]
        message = (
            f"BIT: {u.name} attended {stats['present']} of {stats['total']} classes in {c.title} ({pct}%)."
            if pct != None
            else ""
        )
        rows.append(
            dict(
                id=u.id,
                name=u.name,
                login=u.login,
                status=status,
                message=message,
                sms=bool(u.phone),
                email=bool(u.email),
                **stats,
            )
        )
    return rows


@app.get("/api/me")
@only()
def me():
    return jsonify(
        name=g.user.name,
        role=g.user.role,
        csrf=session["csrf"],
        attendance=personal() if g.user.role == "student" else [],
    )


@app.get("/api/courses")
@only()
def api_courses():
    return jsonify(
        [dict(id=c.id, branch=c.branch, sem=c.sem, title=c.title) for c in choices()]
    )


@app.get("/api/courses/<int:cid>/attendance")
@only("teacher", "admin")
def api_report(cid):
    return jsonify(report(pick(cid), parse_day(request.args.get("day", str(g.today)))))


@app.get("/courses/<int:cid>/report.csv")
@only("admin", "teacher")
def download_report(cid):
    c = pick(cid)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(
        [
            "Branch",
            "Semester",
            "Subject",
            "Student",
            "Username",
            "Present",
            "Classes",
            "Percentage",
            "Absent dates",
        ]
    )

    def safe(text):
        return "'" + text if text.startswith(("=", "+", "-", "@", "'")) else text

    for u in roster(c):
        history = (
            Mark.query.filter_by(student=u.id, course=c.id).order_by(Mark.day).all()
        )
        summary = totals(history)
        w.writerow(
            [
                c.branch,
                c.sem,
                safe(c.title),
                safe(u.name),
                safe(u.login),
                summary["present"],
                summary["total"],
                summary["pct"],
                ", ".join(str(m.day) for m in history if not m.present),
            ]
        )
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="attendance-{cid}.csv"'},
    )


@app.post("/api/courses/<int:cid>/attendance")
@only("teacher")
def save(cid):
    c = pick(cid)
    data = request.get_json() if request.is_json else request.form
    if not isinstance(data, dict) or "day" not in data:
        abort(400)
    day = parse_day(data["day"])
    ids = {str(s.id) for s in roster(c)}
    values = (
        data.get("marks")
        if request.is_json
        else {
            k[2:]: v == "yes"
            for k, v in data.items()
            if k.startswith("m_") and v in ("yes", "no")
        }
    )
    if (
        not ids
        or not isinstance(values, dict)
        or set(values) != ids
        or not all(type(v) == bool for v in values.values())
    ):
        abort(400, "Mark every student. Refresh if the roster changed.")
    existing = {m.student: m for m in Mark.query.filter_by(course=cid, day=day)}
    for key, present in values.items():
        sid = int(key)
        m = existing.get(sid) or Mark(course=cid, day=day, student=sid)
        m.present, m.teacher = present, g.user.id
        db.session.add(m)
    db.session.commit()
    if request.is_json:
        return jsonify(saved=len(values))
    flash(f"Saved attendance for {len(values)} students.")
    return redirect(f"/?course={cid}&day={day}")


@app.post("/notify/<int:cid>/<int:uid>")
@only("teacher")
def notify(cid, uid):
    c = pick(cid)
    u = getuser(uid, "student")
    row = next((r for r in report(c, g.today) if r["id"] == uid), None)
    channel = request.form["channel"]
    if not row or not row["message"] or channel not in ("sms", "email"):
        abort(400)
    if request.form["message"] != row["message"]:
        abort(409, "Attendance changed. Refresh to review.")
    result = deliver(channel, u, row["message"])
    db.session.add(
        Notice(
            teacher=g.user.id, student=uid, course=cid, channel=channel, status=result
        )
    )
    db.session.commit()
    flash(
        {
            "accepted": "Provider accepted the message.",
            "preview": "Preview only. No provider configured.",
            "failed": "Provider request failed. Check configuration.",
        }[result]
    )
    return redirect(f"/?course={cid}#reports")


codes = URLSafeTimedSerializer(app.secret_key, salt="checkin")


def decode():
    payload = request.get_json()
    if not isinstance(payload, dict) or not isinstance(payload.get("token"), str):
        abort(400)
    token = payload["token"]
    try:
        cid, teacher, day, nonce = codes.loads(token, max_age=120)
    except BadData:
        abort(400, "Expired or invalid QR. Ask for a fresh code.")
    c = pick(cid)
    if c.teacher != teacher or day != str(g.today):
        abort(403)
    return c, nonce


@app.post("/api/qr/<int:cid>")
@only("teacher")
def qr(cid):
    c = pick(cid)
    token = codes.dumps([c.id, g.user.id, str(g.today), secrets.token_urlsafe(16)])
    buf = io.BytesIO()
    qrcode.make(token).save(buf, format="PNG")
    return jsonify(
        token=token,
        image="data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
    )


@app.post("/api/checkin")
@only("student")
def scan():
    c, nonce = decode()
    if not Checkin.query.filter_by(student=g.user.id, code=nonce).first():
        db.session.add(Checkin(student=g.user.id, course=c.id, code=nonce))
        db.session.commit()
    return jsonify(title=c.title)


@app.post("/api/scans")
@only("teacher")
def scans():
    c, nonce = decode()
    return jsonify(
        [s.student for s in Checkin.query.filter_by(code=nonce, course=c.id)]
    )


if __name__ == "__main__":
    app.run()
