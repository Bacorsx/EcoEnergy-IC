from django.urls import path

from . import views

app_name = "locales"

urlpatterns = [
    path("", views.local_list, name="lista"),
    path("nuevo/", views.local_create, name="crear"),
    path("tarifas/", views.tarifa_list, name="tarifas"),
    path("tarifas/opciones/", views.tarifa_opciones, name="tarifa_opciones"),
    path("punta/", views.ir_a_local, {"destino": "locales:punta"}, name="ir_punta"),
    path("revisar/", views.ir_a_local, {"destino": "locales:consejos"}, name="ir_consejos"),
    path("<int:pk>/punta/", views.punta_detail, name="punta"),
    path("<int:pk>/", views.local_detail, name="detalle"),
    path("<int:pk>/editar/", views.local_update, name="editar"),
    path("<int:pk>/eliminar/", views.local_delete, name="eliminar"),
    path("<int:pk>/consejos/", views.consejo_list, name="consejos"),
    path("<int:pk>/consejos/marcar/", views.consejo_marcar, name="consejo_marcar"),
]
