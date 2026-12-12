from .dto import UserTaskActivity, UserTaskActivityReport
from .interfaces import Summarizer


class GenerateReportInteractor:
    def __init__(self, summarizer: Summarizer):
        self._summarizer = summarizer

    async def __call__(self, activity: UserTaskActivity) -> UserTaskActivityReport:
        report_text = "No changes"
        if activity.activity:
            report_text = await self._summarizer.summarize(activity)

        return UserTaskActivityReport(
            report_date=activity.report_date,
            user=activity.user,
            monthly_statistics=activity.monthly_statistics,
            overdue_tasks=activity.overdue_tasks,
            upcoming_tasks=activity.upcoming_tasks,
            activity=report_text,
        )
