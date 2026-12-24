from django.urls import path

from . import views

app_name = "mediciones"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("<int:pk>/", views.panel, name="panel"),
    path("<int:pk>/cargar/", views.cargar, name="cargar"),
    path("<int:pk>/plantilla.csv", views.plantilla, name="plantilla"),
    path("cargas/<int:pk>/eliminar/", views.eliminar, name="eliminar"),
]
