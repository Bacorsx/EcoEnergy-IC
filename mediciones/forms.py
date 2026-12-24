from django import forms

from .importador import MAX_BYTES


class CargaForm(forms.Form):
    archivo = forms.FileField(label="Archivo CSV", widget=forms.FileInput(attrs={"accept": ".csv,text/csv"}))
    simulada = forms.BooleanField(
        label="Son datos de ejemplo o simulados", required=False,
        help_text="La app lo avisará en pantalla para no confundirlos con consumo real.",
    )

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        if archivo.size > MAX_BYTES:
            raise forms.ValidationError("El archivo supera 2 MB. Divídelo por meses.")
        return archivo
