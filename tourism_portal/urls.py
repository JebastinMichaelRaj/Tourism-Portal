from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = f"{settings.SITE_NAME} Administration"
admin.site.site_title = f"{settings.SITE_NAME} Admin"
admin.site.index_title = "Manage packages, bookings, customers and reviews"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("packages/", include("packages.urls")),
    path("bookings/", include("bookings.urls")),
    path("reviews/", include("feedback.urls")),
    path("", include("core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
