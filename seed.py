from pathlib import Path
from datetime import date, timedelta
import csv, os, secrets
from models import db, User, Term, Course, Mark, account, username, passphrase

PLAN = {
    "CSE": (
        "Ramesh Rao",
        "Programming in C|Computational Thinking|Python Programming|Digital Logic|Data Structures|Computer Architecture|Database Systems|Operating Systems|Computer Networks|Algorithms|Machine Learning|Web Engineering|Cloud Computing|Information Security|Distributed Systems|Software Project",
    ),
    "ECE": (
        "Anita Menon",
        "Circuit Theory|Electronic Devices|Network Analysis|Digital Circuits|Analog Electronics|Signals and Systems|Microcontrollers|Communication Systems|Digital Signal Processing|VLSI Design|Embedded Systems|Antennas|Wireless Networks|Fiber Optics|Radar Engineering|IoT Project",
    ),
    "Mechanical": (
        "Suresh Kumar",
        "Engineering Drawing|Workshop Practice|Engineering Mechanics|Materials Engineering|Thermodynamics|Manufacturing Processes|Fluid Mechanics|Machine Drawing|Machine Design|Heat Transfer|Robotics|Finite Elements|Automotive Engineering|Industrial Engineering|Energy Systems|Design Project",
    ),
    "Civil": (
        "Meena Iyer",
        "Building Materials|Civil Drawing|Surveying|Construction Methods|Strength of Materials|Geology|Structural Analysis|Hydraulics|Concrete Design|Soil Mechanics|Transportation Engineering|Environmental Engineering|Foundation Design|Steel Structures|Urban Planning|Construction Project",
    ),
}
NAMES = "Aarav Diya Arjun Ananya Vihaan Ishita Kabir Kavya Rohan Nisha Aditya Mira Dev Tara Kiran Priya Rahul Asha Neel Sahana".split()
SURNAMES = "Shah Rao Nair Jain Shetty Das Patel Gowda Kumar Singh Bhat Iyer Joshi Menon Roy Naik".split()


def seed():
    db.create_all()
    if Term.query.first() or User.query.first():
        print("Already initialized. No passwords changed.")
        return
    path = Path.home() / ("BIT-logins-" + secrets.token_hex(4) + ".csv")
    admin = os.getenv("BIT_ADMIN_PASSWORD") or "admin123"
    db.session.add_all(
        [
            Term(id=1, parity=1, maximum=8),
            account("Administrator", "admin", "admin", admin),
        ]
    )
    print(
        "Creating 640 students and hashing passwords. This can take several minutes.",
        flush=True,
    )
    with open(
        path, "x", newline="", encoding="utf8", opener=lambda p, f: os.open(p, f, 0o600)
    ) as out:
        w = csv.writer(out)
        w.writerow(
            ["Role", "Name", "Branch", "Semester", "Username", "Initial password"]
        )
        w.writerow(["admin", "Administrator", "", "", "admin", admin])
        for b, (branch, (staff, titles)) in enumerate(PLAN.items()):
            pw = passphrase(staff)
            teacher = account(staff, "teacher", username(staff), pw)
            db.session.add(teacher)
            db.session.flush()
            w.writerow(["teacher", staff, branch, "", teacher.login, pw])
            for sem in range(1, 9):
                courses = [
                    Course(branch=branch, sem=sem, title=t, teacher=teacher.id)
                    for t in titles.split("|")[2 * sem - 2 : 2 * sem]
                ]
                db.session.add_all(courses)
                db.session.flush()
                for i in range(20):
                    name = (
                        NAMES[i] + " " + SURNAMES[(sem + b * 3 + i - 1) % len(SURNAMES)]
                    )
                    login = f"{username(name)}.{branch.lower()}{sem}"
                    pw = passphrase(name)
                    student = account(
                        name, "student", login, pw, branch=branch, sem=sem
                    )
                    db.session.add(student)
                    db.session.flush()
                    w.writerow(["student", name, branch, sem, login, pw])
                    for j, c in enumerate(courses):
                        for d in range(1, 6):
                            db.session.add(
                                Mark(
                                    student=student.id,
                                    course=c.id,
                                    teacher=teacher.id,
                                    day=date.today() - timedelta(days=d),
                                    present=(i + j + d) % 7 not in (0, 1),
                                )
                            )
                print(branch, sem, flush=True)
    db.session.commit()
    print("Private initial login roster:", path)
