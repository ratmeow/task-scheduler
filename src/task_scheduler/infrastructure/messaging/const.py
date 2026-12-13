WELCOME_EMAIL_HTML = (
    '<h1 style="font-family: Arial, sans-serif; font-size: 24px; color: #1f2937;">'
    "Welcome to Task Scheduler, {login}!"
    "</h1>"
)

REPORT_EMAIL_HTML = '<h1>Task Scheduler report for {report_date}</h1><p style="white-space: pre-wrap;">{activity}</p>'

EMAIL_TEMPLATES = {
    "welcome": WELCOME_EMAIL_HTML,
    "report": REPORT_EMAIL_HTML,
}
