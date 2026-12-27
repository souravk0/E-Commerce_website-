from django.urls import path
from store import views

urlpatterns = [
    path("", views.index),
    path("stripe", views.webhook),
    path("api/<str:action>", views.api),
]
