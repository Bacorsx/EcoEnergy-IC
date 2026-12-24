# dispositivos/views.py
from datetime import timedelta
from django.utils import timezone
from django.db.models import Count, Q
from django.core.paginator import Paginator
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

from core.empresas import limitar_a_empresa
from .models import Device, Product, Measurement, Category, Zone, ProductAlertEvent
from .forms import DeviceForm, ProductForm, ZoneForm


# ------------------------ Consultas por empresa ------------------------
# Las vistas parten siempre de estas funciones, nunca de Modelo.objects,
# para que ninguna pueda olvidar el filtro de empresa.
def zonas_de(user):
    return limitar_a_empresa(Zone.objects.select_related("organization"), user)


def dispositivos_de(user):
    return limitar_a_empresa(Device.objects.select_related("zone", "organization"), user)


def productos_de(user):
    return limitar_a_empresa(
        Product.objects.select_related("device__zone", "organization", "category", "local"), user
    )


def mediciones_de(user):
    return limitar_a_empresa(
        Measurement.objects.filter(product__deleted_at__isnull=True)
        .select_related("product__device", "product__category"),
        user, "product__organization",
    )


def eventos_de(user):
    return limitar_a_empresa(
        ProductAlertEvent.objects.filter(product_alert__product__deleted_at__isnull=True)
        .select_related("product_alert__alert", "product_alert__product__device", "measurement"),
        user, "product_alert__product__organization",
    )


def categorias_con_conteo(user):
    """Las categorías son comunes; el conteo incluye solo los productos del usuario."""
    return Category.objects.annotate(
        product_count=Count("products", filter=Q(products__in=productos_de(user)))
    ).order_by("name")


def filtro_id(request, nombre):
    """Lee un id de la URL. Ignora lo que no sea un número en vez de fallar."""
    valor = request.GET.get(nombre, "")
    return valor if valor.isascii() and valor.isdigit() and len(valor) < 19 else ""


def filtrar_dispositivos(devices, cat, zon):
    if cat:
        devices = devices.filter(
            products__category_id=cat, products__deleted_at__isnull=True
        ).distinct()
    if zon:
        devices = devices.filter(zone_id=zon)
    return devices


# ------------------------ Panel ------------------------
@login_required
def dashboard(request):
    cat = filtro_id(request, "category")
    zon = filtro_id(request, "zone")
    zones = zonas_de(request.user)
    events = eventos_de(request.user)

    counts_by_zone = (
        zones.annotate(n=Count("devices", filter=Q(devices__deleted_at__isnull=True)))
        .values("id", "name", "n").order_by("name")
    )

    # ✅ Conteo semanal por severidad usando eventos
    since = timezone.now() - timedelta(days=7)
    events_week = (
        events.filter(created_at__gte=since)
        .values("product_alert__alert__severity")
        .annotate(n=Count("id"))
        .order_by()
    )
    sev_map = {"GRAVE": 0, "ALTO": 0, "MEDIANO": 0}
    for row in events_week:
        sev = row["product_alert__alert__severity"]
        if sev in sev_map:
            sev_map[sev] = row["n"]

    context = {
        "counts_by_cat": categorias_con_conteo(request.user),
        "counts_by_zone": counts_by_zone,
        "sev_map": sev_map,
        "last_measurements": mediciones_de(request.user).order_by("-measured_at")[:10],
        "recent_alerts_ms": events.order_by("-created_at")[:6],
        "categories": Category.objects.all(),
        "zones": zones,
        "cat_selected": cat,
        "zone_selected": zon,
        "device_cards": filtrar_dispositivos(dispositivos_de(request.user), cat, zon)[:6],
    }
    return render(request, "dispositivos/dashboard.html", context)


# ------------------------ Productos ------------------------
@login_required
def product_list(request):
    cat = filtro_id(request, "category")
    device_id = filtro_id(request, "device")
    q = request.GET.get("q") or ""

    products_qs = productos_de(request.user)
    if cat:
        products_qs = products_qs.filter(category_id=cat)
    if device_id:
        products_qs = products_qs.filter(device_id=device_id)
    if q:
        products_qs = products_qs.filter(name__icontains=q)

    paginator = Paginator(products_qs, 25)
    products_page = paginator.get_page(request.GET.get("page"))

    context = {
        "products": products_page,
        "categories": Category.objects.all(),
        "devices": dispositivos_de(request.user),
        "cat_selected": cat,
        "device_selected": device_id,
        "q": q,
        "is_empty_products": products_page.paginator.count == 0,
    }
    return render(request, "dispositivos/product_list.html", context)


@login_required
def product_detail(request, pk):
    product = get_object_or_404(productos_de(request.user), pk=pk)
    events = eventos_de(request.user).filter(product_alert__product=product)

    context = {
        "product": product,
        "measurements": product.measurements.order_by("-measured_at")[:20],
        # Se cuenta antes de recortar: una consulta ya recortada no admite filtros.
        "alerts_active_count": events.filter(is_resolved=False).count(),
        "events": events.order_by("-created_at")[:10],
    }
    return render(request, "dispositivos/product_detail.html", context)


@login_required
def product_create(request):
    if request.method == "POST":
        form = ProductForm(request.POST, user=request.user)
        if form.is_valid():
            product = form.save()
            messages.success(request, f"Equipo '{product.name}' creado exitosamente.")
            return redirect("dispositivos:product_detail", pk=product.pk)
        messages.error(request, "Por favor corrige los errores indicados.")
    else:
        form = ProductForm(user=request.user)
    return render(request, "dispositivos/product_form.html", {"form": form})


@login_required
def product_update(request, pk):
    product = get_object_or_404(productos_de(request.user), pk=pk)
    if request.method == "POST":
        form = ProductForm(request.POST, instance=product, user=request.user)
        if form.is_valid():
            product = form.save()
            messages.success(request, f"Equipo '{product.name}' actualizado exitosamente.")
            return redirect("dispositivos:product_detail", pk=product.pk)
        messages.error(request, "Por favor corrige los errores indicados.")
    else:
        form = ProductForm(instance=product, user=request.user)
    return render(request, "dispositivos/product_form.html", {
        "form": form,
        "product": product,
        "alerts_active_count": eventos_de(request.user).filter(
            product_alert__product=product, is_resolved=False
        ).count(),
    })


@login_required
def product_delete(request, pk):
    product = get_object_or_404(productos_de(request.user), pk=pk)
    if request.method == "POST":
        name = product.name
        product.delete()
        messages.success(request, f"Equipo '{name}' eliminado exitosamente.")
        return redirect("dispositivos:product_list")
    return render(request, "dispositivos/product_confirm_delete.html", {
        "product": product,
        "alerts_count": eventos_de(request.user).filter(product_alert__product=product).count(),
    })


# ------------------------ Dispositivos ------------------------
@login_required
def device_list(request):
    cat = filtro_id(request, "category")
    zon = filtro_id(request, "zone")
    q = request.GET.get("q") or ""

    devices_qs = filtrar_dispositivos(dispositivos_de(request.user), cat, zon)
    if q:
        devices_qs = devices_qs.filter(name__icontains=q)

    paginator = Paginator(devices_qs, 25)
    devices_page = paginator.get_page(request.GET.get("page"))

    context = {
        "devices": devices_page,
        "categories": Category.objects.all(),
        "zones": zonas_de(request.user),
        "cat_selected": cat,
        "zone_selected": zon,
        "q": q,
        "is_empty_devices": devices_page.paginator.count == 0,
    }
    return render(request, "dispositivos/device_list.html", context)


@login_required
def device_detail(request, pk: int):
    device = get_object_or_404(dispositivos_de(request.user), pk=pk)
    context = {
        "device": device,
        "products": device.products.select_related("category"),
        "measurements_count": mediciones_de(request.user).filter(product__device=device).count(),
        "alerts_active_count": eventos_de(request.user).filter(
            product_alert__product__device=device, is_resolved=False
        ).count(),
    }
    return render(request, "dispositivos/device_detail.html", context)


@login_required
def device_create(request):
    if request.method == "POST":
        form = DeviceForm(request.POST, user=request.user)
        if form.is_valid():
            device = form.save()
            messages.success(request, f"Medidor '{device.name}' creado exitosamente.")
            return redirect("dispositivos:device_detail", pk=device.pk)
        messages.error(request, "Por favor corrige los errores indicados.")
    else:
        form = DeviceForm(user=request.user)
    return render(request, "dispositivos/device_form.html", {"form": form, "title": "Nuevo Medidor"})


@login_required
def device_update(request, pk):
    device = get_object_or_404(dispositivos_de(request.user), pk=pk)
    if request.method == "POST":
        form = DeviceForm(request.POST, instance=device, user=request.user)
        if form.is_valid():
            device = form.save()
            messages.success(request, f"Medidor '{device.name}' actualizado exitosamente.")
            return redirect("dispositivos:device_detail", pk=device.pk)
        messages.error(request, "Por favor corrige los errores indicados.")
    else:
        form = DeviceForm(instance=device, user=request.user)
    return render(request, "dispositivos/device_form.html", {"form": form, "device": device, "title": "Editar Medidor"})


@login_required
def device_delete(request, pk):
    device = get_object_or_404(dispositivos_de(request.user), pk=pk)
    if request.method == "POST":
        name = device.name
        device.delete()
        messages.success(request, f"Medidor '{name}' eliminado exitosamente.")
        return redirect("dispositivos:device_list")
    return render(request, "dispositivos/device_confirm_delete.html", {
        "device": device,
        "measurements_count": mediciones_de(request.user).filter(product__device=device).count(),
    })


# ------------------------ Zonas / Categorías ------------------------
@login_required
def zone_list(request):
    zones = zonas_de(request.user)
    return render(request, "dispositivos/zone_list.html", {
        "zones": zones,
        "is_empty_zones": not zones.exists(),
    })


@login_required
def zone_create(request):
    if not request.user.organization_id:
        messages.error(request, "Tu usuario no tiene empresa. Crea la zona desde el administrador.")
        return redirect("dispositivos:zone_list")
    form = ZoneForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        zone = form.save()
        messages.success(request, f"Zona '{zone.name}' creada exitosamente.")
        return redirect("dispositivos:zone_detail", pk=zone.pk)
    return render(request, "dispositivos/zone_form.html", {"form": form})


@login_required
def zone_detail(request, pk):
    zone = get_object_or_404(zonas_de(request.user), pk=pk)
    devices = zone.devices.all()
    return render(request, "dispositivos/zone_detail.html", {
        "zone": zone,
        "devices": devices,
        "products_count": Product.objects.filter(device__in=devices).count(),
        "is_empty_zone_devices": not devices.exists(),
    })


@login_required
def category_list(request):
    categories = categorias_con_conteo(request.user)
    return render(request, "dispositivos/category_list.html", {
        "categories": categories,
        "is_empty_categories": not categories.exists(),
    })


# ------------------------ Mediciones / Alertas ------------------------
@login_required
def measurement_list(request):
    qs = (
        mediciones_de(request.user)
        .prefetch_related("alert_events__product_alert__alert")  # eventos de alerta
        .order_by("-measured_at")
    )
    product_id = filtro_id(request, "product")
    if product_id:
        qs = qs.filter(product_id=product_id)

    paginator = Paginator(qs, 50)
    measurements = paginator.get_page(request.GET.get("page"))

    context = {
        "measurements": measurements,
        "product_selected": product_id,
        "is_empty_measurements": measurements.paginator.count == 0,
    }
    return render(request, "dispositivos/measurement_list.html", context)


@login_required
def alert_list(request):
    show = "all" if request.GET.get("show") == "all" else "pending"
    qs = eventos_de(request.user).order_by("-created_at")
    if show == "pending":
        qs = qs.filter(is_resolved=False)
    events = Paginator(qs, 50).get_page(request.GET.get("page"))
    return render(request, "dispositivos/alert_list.html", {"events": events, "show": show})


@login_required
@require_POST
def resolve_event(request, pk):
    event = get_object_or_404(eventos_de(request.user), pk=pk)
    if not event.is_resolved:
        event.is_resolved = True
        event.resolved_at = timezone.now()
        event.save(update_fields=["is_resolved", "resolved_at", "updated_at"])
        messages.success(request, "Alerta marcada como resuelta.")
    return redirect("dispositivos:alert_list")
