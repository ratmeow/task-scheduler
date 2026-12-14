from datetime import date

from pydantic import BaseModel

from task_scheduler.application.dto import TaskCompleteStatistics, TaskDeadline, UserInfo


class GeneratedReport(BaseModel):
    report_date: date
    user: UserInfo
    monthly_statistics: TaskCompleteStatistics
    overdue_tasks: list[TaskDeadline]
    upcoming_tasks: list[TaskDeadline]
    activity: str
