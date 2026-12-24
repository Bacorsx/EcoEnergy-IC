from django.shortcuts import render, get_object_or_404, redirect
from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.http import JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from core.empresas import limitar_a_empresa
from .cuentas import datos_de, eliminar
from .forms import DatosForm, EliminarCuentaForm, SignupForm

User = get_user_model()


@login_required
def user_list(request):
    # Filtra por organización del usuario logueado (multitenancy)
    qs = limitar_a_empresa(User.objects.all(), request.user)
    users = qs.order_by("username")
    return render(request, "usuarios/user_list.html", {"users": users})


@login_required
def user_detail(request, pk: int):
    # Restringe el detalle a la organización actual
    qs = limitar_a_empresa(User.objects.all(), request.user)
    user = get_object_or_404(qs, pk=pk)
    return render(request, "usuarios/user_detail.html", {"user": user})


def signup(request):
    # Si ya está autenticado, lo mandamos al dashboard
    if request.user.is_authenticated:
        messages.info(request, "Ya tienes una sesión iniciada.")
        return redirect("dashboard")

    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            user, org = form.save()
            login(request, user)
            messages.success(
                request,
                f"¡Registro completado! Empresa “{org.name}” creada correctamente. Bienvenido a EcoEnergy."
            )
            return redirect("dashboard")
        else:
            messages.error(request, "Por favor corrige los errores indicados.")
    else:
        form = SignupForm()

    return render(request, "usuarios/signup.html", {"form": form})


def privacidad(request):
    return render(request, "usuarios/privacidad.html", {
        "responsable": settings.RESPONSABLE_DATOS,
        "contacto": settings.CONTACTO_DATOS,
    })


@login_required
def cuenta(request):
    form = DatosForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Tus datos se actualizaron.")
        return redirect("cuenta")
    return render(request, "usuarios/cuenta.html", {"form": form})


@login_required
def descargar_datos(request):
    response = JsonResponse(
        datos_de(request.user), json_dumps_params={"ensure_ascii": False, "indent": 2}
    )
    response["Content-Disposition"] = 'attachment; filename="mis-datos-ecoenergy.json"'
    return response


@login_required
def eliminar_cuenta(request):
    es_unica = not request.user.companeros().exists()
    form = EliminarCuentaForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        user = request.user
        logout(request)
        eliminar(user)
        messages.success(request, "Tu cuenta y tus datos personales se eliminaron.")
        return redirect("login")
    return render(request, "usuarios/eliminar_cuenta.html", {"form": form, "es_unica": es_unica})
