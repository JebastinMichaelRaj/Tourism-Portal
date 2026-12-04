from django.urls import path

from . import views

app_name = "bookings"

urlpatterns = [
    path("", views.MyBookingsView.as_view(), name="my_bookings"),
    path("book/<int:package_id>/", views.BookingCreateView.as_view(), name="create"),
    path("manage/", views.AdminBookingListView.as_view(), name="admin_list"),
    path("<int:pk>/", views.BookingDetailView.as_view(), name="detail"),
    path("<int:pk>/cancel/", views.BookingCancelView.as_view(), name="cancel"),
    path("<int:pk>/confirm/", views.BookingConfirmView.as_view(), name="confirm"),
]
