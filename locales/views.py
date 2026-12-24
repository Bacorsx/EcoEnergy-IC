from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.empresas import limitar_a_empresa
from dispositivos.models import Product

from mediciones.analisis import demanda_en_horario

from . import comparacion, consejos, costos, punta, tarifas
from .forms import LocalForm
from .models import ConsejoRevisado, Local, Tarifa


def locales_de(user):
    return limitar_a_empresa(
        Local.objects.select_related("tarifa", "organization").prefetch_related("horarios"), user
    )


def local_activo(request):
    """El último local elegido, para no preguntarlo en cada pantalla."""
    locales = locales_de(request.user)
    return locales.filter(pk=request.session.get("local")).first() or locales.first()


def abrir_local(request, pk):
    """Busca el local dentro de la empresa y lo recuerda."""
    local = get_object_or_404(locales_de(request.user), pk=pk)
    if request.session.get("local") != local.pk:
        request.session["local"] = local.pk
    return local


def _punta(local):
    estado = punta.estado(local)
    return {"estado": estado, "linea": punta.linea_de_dia(local, estado.regla, timezone.now().weekday())}


@login_required
def ir_a_local(request, destino):
    """Entrada del menú: abre la pantalla del local activo."""
    local = local_activo(request)
    if not local:
        messages.info(request, "Primero crea tu local.")
        return redirect("locales:lista")
    return redirect(destino, pk=local.pk)


@login_required
def punta_detail(request, pk):
    local = abrir_local(request, pk)
    contexto = _punta(local)
    r = contexto["estado"].regla
    return render(request, "locales/punta.html", {
        **contexto, "local": local, "locales": locales_de(request.user),
        "horas_abierto": punta.horas_abierto_en_punta(local, r),
        "presencia": punta.estimar(local, r),
        "medido": demanda_en_horario(local, r.desde, r.hasta) if local.opcion == "BT2" else None,
        "diferencia": punta.diferencia_mensual(local),
        "sistema": punta.sistema(local), "por_confirmar": punta.sistema_por_confirmar(local),
        "fuente": punta.FUENTES[punta.sistema(local)],
    })


@login_required
def inicio(request):
    """Responde primero cuánto se gasta y qué equipo pesa más."""
    locales = locales_de(request.user)
    elegido = request.GET.get("local", "")
    local = locales.filter(pk=elegido).first() if elegido.isascii() and elegido.isdigit() and len(elegido) < 19 else None
    local = local or local_activo(request)
    if not local:
        return render(request, "locales/inicio.html", {"local": None})

    abrir_local(request, local.pk)
    pendientes, _ = consejos.para_local(local)
    costo = costos.calcular(local)
    return render(request, "locales/inicio.html", {
        **_punta(local),
        "locales": locales,
        "local": local,
        "costo": costo,
        "comparacion": comparacion.comparar(local, costo.kwh),
        "anio_comparacion": comparacion.ANIO,
        "fuente_comparacion": comparacion.FUENTE,
        "consejos": pendientes[:4],
        "total_consejos": len(pendientes),
        "ahorros": consejos.para_pagar_menos(local),
        "equipos_sin_local": limitar_a_empresa(
            Product.objects.filter(local__isnull=True), request.user
        ).count(),
    })


def _tarifas_de(comuna):
    vigentes = list(Tarifa.objects.vigentes().filter(comuna=comuna).exclude(comuna=""))
    return vigentes, tarifas.empresas_en(vigentes)


@login_required
def tarifa_list(request):
    """Tarifas oficiales de una comuna, separadas por distribuidora y tipo de red."""
    local = local_activo(request)
    escrita = request.GET.get("comuna", local.comuna if local else "")
    comuna = tarifas.nombre_oficial(escrita)
    vigentes, empresas = _tarifas_de(comuna)
    return render(request, "locales/tarifas.html", {
        "comuna": comuna, "comunas": tarifas.comunas(),
        "locales": locales_de(request.user).filter(comuna=comuna),
        "empresas": [{"nombre": nombre, "tarifas": [t for t in vigentes if t.distribuidora == codigo]}
                     for codigo, nombre in empresas],
    })


@login_required
def tarifa_opciones(request):
    """Lo mismo en JSON, para completar el formulario del local al escribir la comuna."""
    comuna = tarifas.nombre_oficial(request.GET.get("comuna", ""))
    vigentes, empresas = _tarifas_de(comuna)
    return JsonResponse({
        "empresas": [{"codigo": codigo, "nombre": nombre} for codigo, nombre in empresas],
        "tarifas": [{"id": t.pk, "empresa": t.distribuidora, "codigo": t.codigo,
                     "texto": f"{t.get_distribuidora_display()} {t.codigo}, {t.detalle}"} for t in vigentes],
    })


@login_required
def local_list(request):
    return render(request, "locales/local_list.html", {"locales": locales_de(request.user)})


def _editar(request, local=None):
    form = LocalForm(request.POST or None, instance=local, user=request.user)
    if request.method == "POST" and form.is_valid():
        local = form.save()
        messages.success(request, f"Se guardó {local.nombre}.")
        return redirect("locales:detalle", pk=local.pk)
    return render(request, "locales/local_form.html", {"form": form, "local": local})


@login_required
def local_create(request):
    if not request.user.organization_id:
        messages.error(request, "Tu usuario no tiene empresa. Crea el local desde el administrador.")
        return redirect("locales:lista")
    return _editar(request)


@login_required
def local_update(request, pk):
    return _editar(request, get_object_or_404(locales_de(request.user), pk=pk))


@login_required
def local_detail(request, pk):
    local = abrir_local(request, pk)
    return render(request, "locales/local_detail.html", {"local": local, "costo": costos.calcular(local)})


@login_required
def local_delete(request, pk):
    local = get_object_or_404(locales_de(request.user), pk=pk)
    if request.method == "POST":
        local.delete()
        messages.success(request, f"Se eliminó {local.nombre}. Sus equipos quedaron sin local.")
        return redirect("locales:lista")
    return render(request, "locales/local_delete.html", {"local": local})


@login_required
def consejo_list(request, pk):
    local = abrir_local(request, pk)
    pendientes, revisados = consejos.para_local(local)
    return render(request, "locales/consejos.html", {
        "local": local, "locales": locales_de(request.user), "grupos": consejos.agrupar(pendientes), "revisados": revisados,
        "normas_revisadas": consejos.NORMAS_REVISADAS,
    })


@login_required
@require_POST
def consejo_marcar(request, pk):
    """Marca un consejo como revisado, o lo devuelve a pendiente."""
    local = get_object_or_404(locales_de(request.user), pk=pk)
    clave = request.POST.get("clave", "")
    pendientes, revisados = consejos.para_local(local)
    if clave in {c.clave for c in pendientes}:
        ConsejoRevisado.objects.get_or_create(
            local=local, clave=clave, defaults={"usuario": request.user}
        )
    elif clave in {c.clave for c in revisados}:
        ConsejoRevisado.objects.filter(local=local, clave=clave).delete()
    return redirect("locales:consejos", pk=local.pk)
