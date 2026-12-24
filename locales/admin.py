from django.contrib import admin

from .models import Horario, Local, Tarifa


@admin.register(Tarifa)
class TarifaAdmin(admin.ModelAdmin):
    list_display = ("distribuidora", "comuna", "codigo", "red", "sector", "vigente_desde", "precio_kwh", "estado")
    list_filter = ("distribuidora", "codigo", "red", "vigente_desde")
    search_fields = ("comuna",)


class HorarioInline(admin.TabularInline):
    model = Horario
    extra = 0


@admin.register(Local)
class LocalAdmin(admin.ModelAdmin):
    list_display = ("nombre", "organization", "rubro", "comuna", "tarifa", "estado")
    list_filter = ("organization", "rubro")
    inlines = [HorarioInline]
