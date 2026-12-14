WELCOME_EMAIL_HTML = (
    '<h1 style="font-family: Arial, sans-serif; font-size: 24px; color: #1f2937;">'
    "Welcome to Task Scheduler, {login}!"
    "</h1>"
)

REPORT_EMAIL_HTML = """\
<h1>Task Scheduler report for {report_date}</h1>
<h2>Activity summary</h2>
<p style="white-space: pre-wrap;">{activity}</p>
<h2>Monthly statistics</h2>
<ul>
  <li>Completed: {completed}</li>
  <li>Remaining: {remaining}</li>
  <li>Overdue: {overdue}</li>
</ul>
<h2>Overdue tasks</h2>
{overdue_tasks}
<h2>Upcoming tasks</h2>
{upcoming_tasks}
"""

EMAIL_TEMPLATES = {
    "welcome": WELCOME_EMAIL_HTML,
    "report": REPORT_EMAIL_HTML,
}
