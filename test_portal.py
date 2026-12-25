"""Run with python -m unittest. Only use a temporary database."""

from datetime import date
from unittest import TestCase
from unittest.mock import patch
import os
from sqlalchemy import create_engine
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable

from app import app, db, User, Course, Term, Mark, Notice, deliver
from seed import PLAN


class Portal(TestCase):
    def setUp(self):
        self.ctx = app.app_context()
        self.ctx.push()
        self.addCleanup(self.ctx.pop)
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        replace = patch.dict(db.engines, {None: engine})
        replace.start()
        self.addCleanup(replace.stop)
        self.addCleanup(db.session.remove)
        db.create_all()
        db.session.add(Term(id=1, parity=1, maximum=8))
        for i, role in enumerate(
            ["admin", "teacher", "student", "teacher", "student"], 1
        ):
            db.session.add(
                User(
                    id=i,
                    name=f"User {i}",
                    role=role,
                    login="admin" if i == 1 else f"u{i}",
                    password="unused",
                    branch="ECE" if i == 5 else "CSE",
                    sem=1,
                )
            )
        db.session.flush()
        db.session.add_all(
            [
                Course(id=1, title="Logic", branch="CSE", sem=1, teacher=2),
                Course(id=2, title="Signals", branch="ECE", sem=1, teacher=4),
            ]
        )
        db.session.commit()
        self.client = app.test_client()
        self.today = date.today().isoformat()

    def as_user(self, i):
        with self.client.session_transaction() as s:
            s.update(uid=i, csrf="test", v=1)

    def post(self, path, **kwargs):
        return self.client.post(path, headers={"X-CSRF-Token": "test"}, **kwargs)

    def test_grades(self):
        self.as_user(2)
        url = "/api/courses/1/attendance"
        for values in [{}, {"5": True}, {"3": "no"}, {"3": True, "5": False}]:
            self.assertEqual(
                self.post(url, json=dict(day=self.today, marks=values)).status_code, 400
            )
        for present in [False, True]:
            self.assertEqual(
                self.post(url, json=dict(day=self.today, marks={"3": present})).json,
                {"saved": 1},
            )
            self.assertEqual(Mark.query.count(), 1)
            self.as_user(3)
            self.assertEqual(
                self.client.get("/api/me").json["attendance"][0]["pct"],
                100 if present else 0,
            )
            self.assertEqual(self.client.get(url).status_code, 403)
            self.as_user(2)
        self.assertEqual(self.client.get("/api/courses/2/attendance").status_code, 403)
        self.assertEqual(self.post("/admin/switch").status_code, 403)
        self.assertEqual(self.client.post("/logout").status_code, 400)

    def test_qr(self):
        self.as_user(2)
        token = self.post("/api/qr/1").json["token"]
        self.as_user(5)
        self.assertEqual(
            self.post("/api/checkin", json={"token": token}).status_code, 403
        )
        self.as_user(3)
        for _ in range(2):
            self.assertEqual(
                self.post("/api/checkin", json={"token": token}).status_code, 200
            )
        self.assertEqual(
            self.post("/api/checkin", json={"token": token + "x"}).status_code, 400
        )
        import time

        with patch("time.time", return_value=time.time() + 180):
            self.assertEqual(
                self.post("/api/checkin", json={"token": token}).status_code, 400
            )
        self.as_user(2)
        self.assertEqual(self.post("/api/scans", json={"token": token}).json, [3])
        self.assertEqual(Mark.query.count(), 0)

    def test_terms(self):
        self.as_user(1)
        self.assertEqual(self.post("/admin/extend").status_code, 302)
        self.assertEqual(db.session.get(Term, 1).maximum, 10)
        self.post("/admin/switch")
        self.as_user(2)
        self.assertEqual(self.client.get("/api/courses").json, [])
        self.assertEqual(self.client.get("/?course=1").status_code, 403)
        self.as_user(1)
        self.post("/admin/switch")
        self.assertEqual(len(self.client.get("/api/courses").json), 2)

    def test_accounts(self):
        self.as_user(1)
        f = dict(branch="CSE", sem=1, name="Vijay Rao", password="Vijay-Pearl-9537")
        for role in ["teacher", "student"]:
            self.assertEqual(self.post("/admin/" + role, data=f).status_code, 200)
        teacher = User.query.filter_by(login="vijay.rao").one()
        u = User.query.filter_by(login="vijay.rao.cse1").one()
        self.post("/admin/assign", data={**f, "teacher": teacher.id, "course": 1})
        self.assertEqual(db.session.get(Course, 1).teacher, teacher.id)
        self.as_user(2)
        self.assertEqual(self.client.get("/?course=1").status_code, 403)
        self.post("/logout")
        self.client.get("/login")
        with self.client.session_transaction() as s:
            csrf = s["csrf"]
        self.assertEqual(
            self.client.post(
                "/login", data=dict(login=u.login, password=f["password"], csrf=csrf)
            ).status_code,
            302,
        )
        self.assertEqual(self.client.get("/api/me").json["role"], "student")
        self.as_user(1)
        self.post("/admin/reset", data={**f, "uid": u.id})
        self.assertEqual(u.version, 2)
        self.post("/admin/delete", data={**f, "uid": u.id})
        self.assertFalse(u.active)
        self.assertTrue(teacher.active)

    @patch.dict(os.environ, {}, clear=True)
    def test_messages(self):
        self.as_user(2)
        u = db.session.get(User, 3)
        u.phone = "+12025550101"
        u.email = "test@example.invalid"
        db.session.add(
            Mark(course=1, student=3, teacher=2, day=date.today(), present=False)
        )
        db.session.commit()
        row = self.client.get("/api/courses/1/attendance").json[0]
        for channel in ("sms", "email"):
            self.assertEqual(
                self.post(
                    "/notify/1/3", data={"channel": channel, "message": row["message"]}
                ).status_code,
                302,
            )
        self.assertEqual(Notice.query.filter_by(status="preview").count(), 2)
        with patch.dict(
            os.environ,
            TWILIO_ACCOUNT_SID="AC" + "a" * 32,
            TWILIO_AUTH_TOKEN="token",
            TWILIO_FROM="+12025550102",
            SMTP_HOST="example.invalid",
            SMTP_USER="x@example.invalid",
            SMTP_PASSWORD="test",
        ), patch("notify.urlopen") as send, patch("notify.smtplib.SMTP") as smtp:
            send.return_value.__enter__.return_value.status = 201
            for channel in ("sms", "email"):
                self.assertEqual(deliver(channel, u, "test"), "accepted")
            smtp.return_value.__enter__.return_value.send_message.assert_called_once()
            send.assert_called_once()

    def test_schema(self):
        for table in db.metadata.sorted_tables:
            self.assertIn(
                "CREATE TABLE", str(CreateTable(table).compile(dialect=mysql.dialect()))
            )
        for staff, courses in PLAN.values():
            self.assertEqual(len(set(courses.split("|"))), 16)

    def test_import(self):
        from storage import copy_demo
        from click import ClickException
        from sqlalchemy import text

        dst = create_engine("sqlite://")
        self.addCleanup(dst.dispose)
        db.metadata.create_all(dst)
        with dst.begin() as con:
            con.execute(
                text(
                    "CREATE TABLE users (username TEXT, role TEXT, password_hash TEXT)"
                )
            )
            con.execute(
                text("INSERT INTO users VALUES ('admin','admin','scrypt:sample')")
            )
        copy_demo(db.engine, dst)
        with dst.connect() as con:
            self.assertEqual(
                con.execute(text("SELECT count(*) FROM bit_account")).scalar(), 5
            )
            self.assertEqual(
                con.execute(
                    text("SELECT password FROM bit_account WHERE role='admin'")
                ).scalar(),
                "scrypt:sample",
            )
        with self.assertRaises(ClickException):
            copy_demo(db.engine, dst)

    def test_html_register_and_csv(self):
        self.as_user(2)
        response = self.post(
            "/api/courses/1/attendance", data=dict(day=self.today, m_3="no")
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(b"0 of 1", self.client.get("/?course=1").data)
        self.assertIn(
            self.today.encode(), self.client.get("/courses/1/report.csv").data
        )
        self.as_user(3)
        self.assertEqual(self.client.get("/courses/1/report.csv").status_code, 403)
        self.assertIn(b"Absent", self.client.get("/").data)
