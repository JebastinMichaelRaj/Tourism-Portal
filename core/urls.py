from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("dashboard/", views.CustomerDashboardView.as_view(), name="dashboard"),
    path("manage/dashboard/", views.AdminDashboardView.as_view(), name="admin_dashboard"),
]
