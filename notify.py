import smtplib, ssl, os, re
from email.message import EmailMessage
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from base64 import b64encode
from flask import abort


def deliver(channel, student, text):
    env = os.environ
    if channel == "sms":
        if not student.phone:
            abort(400, "Add a parent phone number first.")
        sid = env.get("TWILIO_ACCOUNT_SID", "")
        token = env.get("TWILIO_AUTH_TOKEN")
        source = env.get("TWILIO_FROM")
        if not (sid and token and source):
            return "preview"
        if not re.fullmatch("AC[0-9a-fA-F]{32}", sid):
            return "failed"
        auth = b64encode(f"{sid}:{token}".encode()).decode()
        data = urlencode({"To": student.phone, "Body": text, "From": source}).encode()
        req = Request(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
            data,
            {"Authorization": "Basic " + auth},
        )
        try:
            with urlopen(req, timeout=10) as response:
                return "accepted" if response.status == 201 else "failed"
        except OSError:
            return "failed"
    if not student.email:
        abort(400, "Add a parent email first.")
    if not all(env.get(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD")):
        return "preview"
    mail = EmailMessage()
    mail["From"] = env["SMTP_USER"]
    mail["To"] = student.email
    mail["Subject"] = "BIT attendance update"
    mail.set_content(text)
    try:
        with smtplib.SMTP(
            env["SMTP_HOST"], int(env.get("SMTP_PORT", "587")), timeout=10
        ) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(env["SMTP_USER"], env["SMTP_PASSWORD"])
            smtp.send_message(mail)
        return "accepted"
    except (OSError, ValueError):
        return "failed"
