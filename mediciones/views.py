import csv
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.empresas import limitar_a_empresa
from dispositivos.models import Measurement
from locales.views import locales_de

from . import analisis, grafico, importador
from .forms import CargaForm
from .models import Importacion

SEMANAS = analisis.DIAS_ANALISIS // grafico.DIAS


def _entero(texto, omision):
    return int(texto) if texto.isascii() and texto.isdigit() and len(texto) < 19 else omision


@login_required
def inicio(request):
    local = locales_de(request.user).first()
    if not local:
        messages.info(request, "Crea un local antes de cargar lecturas.")
        return redirect("locales:lista")
    return redirect("mediciones:panel", pk=local.pk)


@login_required
def panel(request, pk):
    """Qué cambió, cuánto costó y qué tan cerca estuvo la estimación."""
    local = get_object_or_404(locales_de(request.user), pk=pk)
    resultado = analisis.analizar(local)
    contexto = {
        "local": local, "locales": locales_de(request.user), "analisis": resultado,
        "importaciones": Importacion.objects.filter(
            Q(local=local) | Q(pk__in=Measurement.objects.filter(product__local=local).values("importacion"))
        ).select_related("usuario"),
    }
    if resultado.puntos:
        for e in resultado.eventos:
            e.semana = _semana(e, resultado)
        contexto.update(_grafico(request, local, resultado))
    return render(request, "mediciones/panel.html", contexto)


def _semana(evento, resultado):
    return (evento.inicio - resultado.desde).days // grafico.DIAS


def _grafico(request, local, resultado):
    """Sin elección, muestra el equipo y la semana del cambio más grande."""
    medidos = [e for e in local.equipos.all() if e.pk in resultado.puntos]
    elegido = _entero(request.GET.get("equipo", ""), None)
    equipo = next((e for e in medidos if e.pk == elegido), None)
    propios = [e for e in resultado.eventos if equipo is None or e.equipo.pk == equipo.pk]
    if equipo is None:
        equipo = propios[0].equipo if propios else medidos[0]
        propios = [e for e in propios if e.equipo.pk == equipo.pk]

    omision = _semana(propios[0], resultado) if propios else SEMANAS - 1
    semana = min(_entero(request.GET.get("semana", ""), omision), SEMANAS - 1)
    comienzo = resultado.desde + timedelta(days=semana * grafico.DIAS)
    return {
        "medidos": medidos, "equipo": equipo, "semana": semana, "comienzo": comienzo,
        "termino": comienzo + timedelta(days=grafico.DIAS, hours=-1),
        "anterior": semana - 1 if semana > 0 else None,
        "siguiente": semana + 1 if semana < SEMANAS - 1 else None,
        "grafico": grafico.semana(resultado.puntos[equipo.pk], comienzo, propios),
    }


@login_required
def cargar(request, pk):
    local = get_object_or_404(locales_de(request.user), pk=pk)
    form = CargaForm(request.POST or None, request.FILES or None)
    errores = []
    if request.method == "POST" and form.is_valid():
        archivo = form.cleaned_data["archivo"]
        try:
            lecturas = importador.leer_csv(archivo.read(), local)
            carga, avisos = importador.guardar(
                lecturas, local, request.user, archivo.name, form.cleaned_data["simulada"]
            )
        except importador.ErrorDeImportacion as error:
            errores = error.errores
        else:
            repetidas = f" {carga.repetidas} ya estaban y no se duplicaron." if carga.repetidas else ""
            messages.success(request, f"Se guardaron {carga.nuevas} lecturas.{repetidas}")
            for aviso in avisos:
                messages.warning(request, aviso)
            return redirect("mediciones:panel", pk=local.pk)
    return render(request, "mediciones/cargar.html", {
        "local": local, "form": form, "errores": errores, "equipos": local.equipos.all(),
    })


@login_required
def plantilla(request, pk):
    """CSV con los nombres de los equipos. Deja kwh vacío: la app no inventa lecturas."""
    local = get_object_or_404(locales_de(request.user), pk=pk)
    respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = 'attachment; filename="lecturas.csv"'
    respuesta.write("\ufeff")  # para que Excel muestre bien las tildes
    escritor = csv.writer(respuesta, delimiter=";")
    escritor.writerow(importador.COLUMNAS)
    ayer = timezone.now().replace(hour=8, minute=0) - timedelta(days=1)
    for equipo in local.equipos.all():
        escritor.writerow([f"{ayer:%Y-%m-%d %H:%M}", equipo.name, ""])
    return respuesta


@login_required
def eliminar(request, pk):
    carga = get_object_or_404(
        limitar_a_empresa(Importacion.objects.select_related("local"), request.user, "local__organization"), pk=pk
    )
    if request.method == "POST":
        carga.delete()
        messages.success(request, "Se eliminó la carga con sus lecturas.")
        return redirect("mediciones:inicio")
    return render(request, "mediciones/eliminar.html", {"carga": carga})
