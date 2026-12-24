from django.conf import settings
from django.db import models


class Importacion(models.Model):
    """Una carga de lecturas. Permite saber de dónde salió cada dato y deshacerla completa."""

    local = models.ForeignKey("locales.Local", on_delete=models.CASCADE, related_name="importaciones")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    archivo = models.CharField(max_length=200)
    simulada = models.BooleanField("son datos de ejemplo o simulados", default=False)
    fecha = models.DateTimeField(auto_now_add=True)
    nuevas = models.PositiveIntegerField(default=0)
    repetidas = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.archivo} ({self.fecha:%d-%m-%Y})"
