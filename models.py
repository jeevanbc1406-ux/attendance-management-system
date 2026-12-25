from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash
import re, secrets

db = SQLAlchemy()
C = db.Column
I = db.Integer
S = db.String


class Term(db.Model):
    __tablename__ = "bit_term"
    id = C(I, primary_key=True)
    parity = C(I, nullable=False, default=1)
    maximum = C(I, nullable=False, default=8)


class User(db.Model):
    __tablename__ = "bit_account"
    id = C(I, primary_key=True)
    name = C(S(90), nullable=False)
    login = C(S(100), unique=True, nullable=False)
    password = C(S(255), nullable=False)
    role = C(S(10), nullable=False)
    version = C(I, default=1, nullable=False)
    branch = C(S(32))
    sem = C(I)
    phone = C(S(18))
    email = C(S(180))
    active = C(db.Boolean, default=True, nullable=False)


class Course(db.Model):
    __tablename__ = "bit_course"
    id = C(I, primary_key=True)
    branch = C(S(32), nullable=False)
    sem = C(I, nullable=False)
    title = C(S(90), nullable=False)
    teacher = C(I, db.ForeignKey(User.id), nullable=False)
    __table_args__ = (db.UniqueConstraint("branch", "sem", "title"),)


class Mark(db.Model):
    __tablename__ = "bit_mark"
    id = C(I, primary_key=True)
    course = C(I, db.ForeignKey(Course.id), nullable=False)
    student = C(I, db.ForeignKey(User.id), nullable=False)
    day = C(db.Date, nullable=False)
    present = C(db.Boolean, nullable=False)
    teacher = C(I, db.ForeignKey(User.id), nullable=False)
    __table_args__ = (db.UniqueConstraint("course", "day", "student"),)


class Checkin(db.Model):
    __tablename__ = "bit_scan"
    id = C(I, primary_key=True)
    course = C(I, db.ForeignKey(Course.id))
    student = C(I, db.ForeignKey(User.id))
    code = C(S(60))
    __table_args__ = (db.UniqueConstraint("student", "code"),)


class Notice(db.Model):
    __tablename__ = "bit_notice"
    id = C(I, primary_key=True)
    student = C(I, db.ForeignKey(User.id))
    teacher = C(I, db.ForeignKey(User.id))
    course = C(I, db.ForeignKey(Course.id))
    channel = C(S(8))
    status = C(S(20))
    created = C(db.DateTime, server_default=db.func.now())


def username(name):
    return ".".join(name.lower().split())


def passphrase(name):
    words = "river cloud fern tiger cedar mint maple coast coral kite mango robin blue lotus pine lake moon plum sand pearl rain amber stone lime lion fox sage snowy star ocean rose hill".split()
    first = re.sub("[^a-zA-Z]", "", name.split()[0])[:16] or "Campus"
    return f"{first}-{secrets.choice(words)}-{secrets.choice(words)}-{secrets.randbelow(10000):04}"


def account(name, role, login, password, **values):
    return User(
        name=name,
        login=login,
        password=generate_password_hash(password),
        role=role,
        **values,
    )
