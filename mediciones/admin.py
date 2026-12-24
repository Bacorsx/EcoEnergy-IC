from django.contrib import admin

from .models import Importacion


@admin.register(Importacion)
class ImportacionAdmin(admin.ModelAdmin):
    list_display = ("archivo", "local", "usuario", "simulada", "nuevas", "repetidas", "fecha")
    list_filter = ("simulada",)
    readonly_fields = ("local", "usuario", "archivo", "nuevas", "repetidas", "fecha")

    def has_add_permission(self, request):
        return False
