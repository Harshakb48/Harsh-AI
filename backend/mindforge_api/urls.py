from django.urls import include, path

urlpatterns = [
    path("api/", include("agents.urls")),
    path("api/", include("chat.urls")),
]
