from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.empresas import limitar_a_empresa
from dispositivos.models import Product

from . import consejos, costos
from .forms import LocalForm
from .models import ConsejoRevisado, Local


def locales_de(user):
    return limitar_a_empresa(
        Local.objects.select_related("tarifa", "organization").prefetch_related("horarios"), user
    )


@login_required
def inicio(request):
    """Responde primero cuánto se gasta y qué equipo pesa más."""
    locales = locales_de(request.user)
    elegido = request.GET.get("local", "")
    local = locales.filter(pk=elegido).first() if elegido.isascii() and elegido.isdigit() and len(elegido) < 19 else None
    local = local or locales.first()
    if not local:
        return render(request, "locales/inicio.html", {"local": None})

    pendientes, _ = consejos.para_local(local)
    return render(request, "locales/inicio.html", {
        "locales": locales,
        "local": local,
        "costo": costos.calcular(local),
        "consejos": pendientes[:3],
        "total_consejos": len(pendientes),
        "equipos_sin_local": limitar_a_empresa(
            Product.objects.filter(local__isnull=True), request.user
        ).count(),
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
    local = get_object_or_404(locales_de(request.user), pk=pk)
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
    local = get_object_or_404(locales_de(request.user), pk=pk)
    pendientes, revisados = consejos.para_local(local)
    return render(request, "locales/consejos.html", {
        "local": local, "pendientes": pendientes, "revisados": revisados,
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
