from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name="home"),
    path("result", views.result, name="result"),
    path("weekly", views.weekly_forecast, name="weekly_forecast"),
    path("daily/<str:city>/<str:date>", views.daily_detail, name="daily_detail"),
]
