from django.urls import path

from . import views

app_name = "feedback"

urlpatterns = [
    path("moderation/", views.ModerationListView.as_view(), name="moderation"),
    path("package/<int:package_id>/new/", views.ReviewCreateView.as_view(), name="create"),
    path("<int:pk>/edit/", views.ReviewUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.ReviewDeleteView.as_view(), name="delete"),
    path("<int:pk>/moderate/", views.ReviewModerateView.as_view(), name="moderate"),
]
