from dishka import Provider, Scope, provide

from summarizator.application.interactors import GenerateReportInteractor


class SummarizatorProvider(Provider):
    generate_report = provide(GenerateReportInteractor, scope=Scope.REQUEST)
