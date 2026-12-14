from django.urls import path

from .views import AgentProfileListView, AgentRunDetailView, AgentRunListCreateView
from .agent_views import AgentExecuteView

urlpatterns = [
    path("agent/execute/", AgentExecuteView.as_view(), name="agent-execute"),
    path("agents/", AgentProfileListView.as_view(), name="agent-profiles"),
    path("agent-runs/", AgentRunListCreateView.as_view(), name="agent-run-list-create"),
    path("agent-runs/<int:run_id>/", AgentRunDetailView.as_view(), name="agent-run-detail"),
]
