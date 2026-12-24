from django import forms
from django.db import transaction

from dispositivos.forms import EmpresaFormMixin

from .models import Horario, Local, Tarifa


class LocalForm(EmpresaFormMixin, forms.ModelForm):
    """Datos del local y un tramo de horario por día. Un día vacío significa cerrado."""

    class Meta:
        model = Local
        fields = [
            "nombre", "rubro", "comuna", "direccion", "tarifa", "kw_contratados", "punta",
            "trabajadores", "instalacion_declarada",
        ]
        help_texts = {
            "direccion": "Opcional. No se usa para el cálculo.",
            "tarifa": "Compárala con tu boleta: debe coincidir la tarifa y el tipo de red.",
            "kw_contratados": "Aparece en tu boleta como potencia contratada.",
            "punta": "También aparece en tu boleta.",
            "trabajadores": "Sirve para mostrarte las obligaciones que te corresponden.",
        }

    GRUPOS = [
        ("Tu local", ["nombre", "rubro", "comuna", "direccion"]),
        ("Datos de tu boleta", ["tarifa", "kw_contratados", "punta"]),
        ("Seguridad y personas", ["trabajadores", "instalacion_declarada"]),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tarifa"].queryset = Tarifa.objects.filter(estado="ACTIVO")
        actuales = {h.dia: h for h in self.instance.horarios.all()} if self.instance.pk else {}
        for dia, nombre in Horario.DIAS:
            for campo in ("abre", "cierra"):
                self.fields[f"{campo}_{dia}"] = forms.TimeField(
                    required=False, label=f"{nombre}: {campo}",
                    initial=getattr(actuales.get(dia), campo, None),
                    widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                )

    def grupos(self):
        return [(titulo, [self[n] for n in nombres]) for titulo, nombres in self.GRUPOS]

    def filas_horario(self):
        return [(nombre, self[f"abre_{dia}"], self[f"cierra_{dia}"]) for dia, nombre in Horario.DIAS]

    def clean(self):
        cleaned = super().clean()
        if not self.instance.organization_id:
            self.instance.organization = self.user.organization
        for dia, nombre in Horario.DIAS:
            abre, cierra = cleaned.get(f"abre_{dia}"), cleaned.get(f"cierra_{dia}")
            con_error = f"abre_{dia}" in self.errors or f"cierra_{dia}" in self.errors
            if (abre is None) != (cierra is None) and not con_error:
                self.add_error(f"cierra_{dia}", f"{nombre}: completa la apertura y el cierre.")
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        local = super().save(commit=commit)
        if commit:
            local.horarios.all().delete()
            Horario.objects.bulk_create(
                Horario(local=local, dia=dia, abre=self.cleaned_data[f"abre_{dia}"],
                        cierra=self.cleaned_data[f"cierra_{dia}"])
                for dia, _ in Horario.DIAS if self.cleaned_data.get(f"abre_{dia}") is not None
            )
        return local
