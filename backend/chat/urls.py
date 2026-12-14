from django.urls import path

from .views import ChatView, ConversationDetailView, ConversationListView, health_check
from .auth_views import CsrfView, CurrentUserView, LoginView, LogoutView, RegistrationView
from .memory_views import (
    ApproveMemorySuggestionView,
    ConversationMemorySuggestionsView,
    DismissMemorySuggestionView,
    MemoryDetailView,
    MemoryListView,
    MemorySettingsView,
    MemorySuggestionListView,
)

urlpatterns = [
    path("", health_check, name="health-check"),
    path("chat/", ChatView.as_view(), name="chat"),
    path("auth/csrf/", CsrfView.as_view(), name="csrf"),
    path("auth/register/", RegistrationView.as_view(), name="register"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/me/", CurrentUserView.as_view(), name="current-user"),
    path("conversations/", ConversationListView.as_view(), name="conversation-list"),
    path("conversations/<int:conversation_id>/", ConversationDetailView.as_view(), name="conversation-detail"),
    path("memory/settings/", MemorySettingsView.as_view(), name="memory-settings"),
    path("memories/", MemoryListView.as_view(), name="memory-list"),
    path("memories/<int:memory_id>/", MemoryDetailView.as_view(), name="memory-detail"),
    path("memory/suggestions/", MemorySuggestionListView.as_view(), name="memory-suggestion-list"),
    path("conversations/<int:conversation_id>/memory-suggestions/", ConversationMemorySuggestionsView.as_view(), name="conversation-memory-suggestions"),
    path("memory/suggestions/<int:suggestion_id>/approve/", ApproveMemorySuggestionView.as_view(), name="memory-suggestion-approve"),
    path("memory/suggestions/<int:suggestion_id>/", DismissMemorySuggestionView.as_view(), name="memory-suggestion-dismiss"),
]
