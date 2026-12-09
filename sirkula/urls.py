"""
URL configuration for sirkula project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve as serve_media

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/core/", include("apps.core.api_urls")),
    path("api/v1/accounts/", include("apps.accounts.api_urls_drf")),
    path("api/v1/marketplace/", include("apps.marketplace.api_urls")),
    path("api/v1/wardrobe/", include("apps.wardrobe.api_urls_drf")),
    path("api/v1/outfits/", include("apps.outfits.api_urls_drf")),
    path("api/v1/transactions/", include("apps.transactions.api_urls_drf")),
    path("api/v1/bartering/", include("apps.bartering.api_urls_drf")),
    path("", include("apps.core.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("wardrobe/", include("apps.wardrobe.urls")),
    path("marketplace/", include("apps.marketplace.urls")),
    path("barter/", include("apps.bartering.urls")),
    path("outfits/", include("apps.outfits.urls")),
    path("transactions/", include("apps.transactions.urls")),
]

if settings.DEBUG:
    urlpatterns += [
        path("__reload__/", include("django_browser_reload.urls")),
    ]
    # Serve media files (foto produk) saat development
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # PWS menjalankan Gunicorn tanpa web server terpisah untuk /media/, jadi
    # Django sendiri yang melayani foto produk dan avatar saat DEBUG=False.
    urlpatterns += [
        re_path(
            r"^%s(?P<path>.*)$" % settings.MEDIA_URL.lstrip("/"),
            serve_media,
            {"document_root": settings.MEDIA_ROOT},
        ),
    ]
