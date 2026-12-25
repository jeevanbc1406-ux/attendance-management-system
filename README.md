# BIT Attendance

A Flask campus attendance portal for administrators, faculty and students. The included dataset is fictional. The four branch names and initial faculty names follow the old demo. Course lists are examples, not an official syllabus.

## Start on Windows

1. Install Python 3.11 or newer with the Windows Python launcher. Extract the complete ZIP into a new writable folder. Keep your previous project intact.
2. Double-click **Start.bat**. Internet is needed for the first dependency install. A browser opens at http://127.0.0.1:5055. Keep the terminal open while using the app. Ctrl+C stops it.
3. For the prepared ZIP, use the separate **BIT-Logins.csv**. Keep this file private and out of source control. To test one class, filter the roster for CSE, semester 1. Sign in as Ramesh Rao and open a separate browser profile for a student. A single browser profile shares its login across tabs.
4. Click your name to change a password or sign out. The CSV includes initial credentials only. A reset replaces the old password and ends old sessions. The new password is shown once. Only password hashes are stored in the database.

The default portable database lives at `instance/bit.db`. Back up that file with the server stopped. Do not replace it with another ZIP's copy once you have made changes. This version does not read legacy attendance records. Neither installer runs the old destructive SQL script.

### From source without the prepared database

Run Start.bat or use the following in PowerShell from this folder.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask seed
.\.venv\Scripts\python.exe launch.py
```

A fresh seed can take several minutes. It creates a different private **BIT-logins-xxxxxxxx.csv** in your home folder. On Windows, type `%USERPROFILE%` into Explorer. The terminal prints the filename. Seeding an initialized database leaves passwords unchanged. Demo admin is `admin` with the previous demo password unless BIT_ADMIN_PASSWORD was set before seeding. The launcher binds to this computer only.

## First walkthrough

- **Admin** starts with 320 active students. Click the semester selector to switch between 1, 3, 5, 7 and 2, 4, 6, 8. Switching is campus-wide. It does not promote students or erase marks. Add another odd/even pair to extend the range through semester 20. New semesters start empty.
- Choose branch and semester, then **View class**. Use **Students → Manage** to set a parent's international phone number with country code or email, reset a password, or remove an account. Deletion disables login and removes contact details. Historical marks and student identity remain for recordkeeping.
- Use **Faculty → Add faculty**, then **Subjects** to create or reassign a course. Reassignment transfers access to the course's historical report. Teacher usernames use lowercase names with dots. Student logins add branch and semester. Name collisions receive a numeric suffix. You can choose an initial password of 12 or more characters or let the app generate a name, two random words and four digits.
- **Teacher** chooses an assigned branch, semester, subject and class date. Click **Load roster**, mark everyone, review and save. Each student has one mark per subject per calendar date. Resaving updates it. The demo starts with five sample dates for each of two subjects per class.
- **Monitor & notify** shows cumulative attendance across saved dates. Less than 75% is flagged. Download the CSV for absent dates or use **Notify** to review a parent message. The message uses saved attendance only. Recipients are blank by default. No automatic messages are sent.
- **Student** can view only their own active subject totals and date history and submit a QR check-in. Teachers finalize marks.

## Phone, QR and face matching

This is an installable progressive web app. Serve it over HTTPS at an address the phone can reach. A phone cannot access your PC's localhost. Use Chrome's Install app or Safari's Share → Add to Home Screen. The app needs a connection for attendance data. Only public assets are cached. No native APK or iOS binary is included.

For today's class, click **Show QR**. Students signed in to that class use **Scan QR** on their phones. Codes last two minutes. Keep the QR open until scans appear. Scan results are suggestions. Check the physical roster before saving because a code can be shared. Existing explicit marks take priority.

**Face match** needs HTTPS or localhost, a supported camera, lawful consent and a manual alternative. With one face visible, choose the verified student and enroll them. Match against those enrolled on this register page. Descriptors are held only in page memory. Closing the camera stops video. Clear faces or leave the page to discard enrollment. No images or descriptors go to the server. This is a demonstration without liveness detection or accuracy guarantees. Never base disciplinary decisions on a match.

## Optional MySQL

Run the ZIP once in portable mode to install dependencies, then stop it. Back up MySQL. Copy .env.example to .env and set BIT_STORAGE=mysql plus your MySQL connection information, including MYSQL_DB=attendance_demo if that is the intended database. Use a private account with appropriate permissions. The schema must exist. Run one of the following options.

- **Prepared ZIP** — run `.\.venv\Scripts\python.exe -m flask import-demo` to copy the portable accounts, courses, term settings and marks into empty bit_* tables. This is a one-time copy. It skips QR events and notification logs. If your old users table has a migrated admin password hash, that password takes precedence over the admin CSV entry. Other legacy records remain in their original tables. There is no automatic mapping from the old subjects to the new curriculum.
- **Fresh demo** — run `.\.venv\Scripts\python.exe -m flask seed` to populate empty BIT tables with freshly generated credentials.

After either operation run Start.bat. To return to the portable database, set BIT_STORAGE=sqlite and restart. The two stores do not sync.

## Optional parent messaging

Fill in .env on the server and restart. SMS uses the Twilio Messages API and needs TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM. Email needs SMTP_HOST, SMTP_PORT, SMTP_USER and SMTP_PASSWORD for STARTTLS. Use verified senders, consented contacts and the provider's local regulatory setup. Real messages may incur charges. Missing provider settings record a preview. Accepted means the provider accepted a request, not confirmed delivery. Check provider logs before retrying an uncertain delivery.

## API and tests

Use the same authenticated browser session. GET /api/me returns the role and csrf field. Send that value as X-CSRF-Token for JSON POSTs. Login is via the regular /login form with its CSRF field. Cookies are required.

| Request | Purpose |
| --- | --- |
| GET /api/me | Own profile and student attendance |
| GET /api/courses | Active accessible subjects |
| GET /api/courses/ID/attendance?day=YYYY-MM-DD | Teacher or admin roster with daily status and cumulative totals |
| POST /api/courses/ID/attendance | Assigned teacher. JSON example `{"day":"2026-01-20","marks":{"3":true,"4":false}}`. Supply every actual student ID in the roster |
| POST /api/qr/ID | Assigned teacher generates an expiring code |
| POST /api/checkin | Student submits JSON containing token |
| POST /api/scans | Assigned teacher polls using the same token |
| GET /courses/ID/report.csv | Admin or assigned teacher export |

Run `python -m unittest -v` inside the virtual environment. Tests use disposable databases and mocked providers.

## Deployment boundaries

This is a local demo. Before hosting real records, replace demo credentials, remove sample data, restrict access, configure a persistent random FLASK_SECRET_KEY, enable BIT_HTTPS=1 behind HTTPS, use a production WSGI server and enforce login rate limits. Set retention policies for exports, inactive accounts, scans and notices. Keep the CSV separate from the app, distribute credentials individually and remove the roster when no longer needed. The public static folder must never contain credentials.

Bundled browser libraries are jsQR 1.4.0 and @vladmandic/face-api 1.7.15 with the tiny detector, tiny landmarks and recognition weights. License files are in static/vendor. Python dependencies are listed in requirements.txt.
