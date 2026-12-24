// Muestra solo las distribuidoras y tarifas de la comuna escrita.
// Sin JavaScript el formulario funciona igual: el servidor revisa los mismos datos al guardar.
(() => {
  const form = document.getElementById("form-local");
  if (!form) return;
  const { comuna, distribuidora, opcion_tarifa: opcion, tarifa } = form.elements;
  const todas = [...distribuidora.options].map((o) => [o.value, o.text]);
  const ayuda = document.createElement("small");
  ayuda.className = "ayuda-comuna";
  ayuda.setAttribute("role", "status");
  distribuidora.after(ayuda);
  let datos = { empresas: [], tarifas: [] };
  let pedido = 0;

  function grupo(nombre, opciones) {
    const g = document.createElement("optgroup");
    g.label = nombre;
    g.append(...opciones.map(([valor, texto]) => new Option(texto, valor)));
    return g;
  }

  function mostrarEmpresas() {
    const elegida = distribuidora.value;
    const aqui = new Set(datos.empresas.map((e) => e.codigo));
    const generales = todas.filter(([v]) => v === "NO_SE").map(([v, t]) => new Option(t, v));
    const cerca = todas.filter(([v]) => aqui.has(v));
    const resto = todas.filter(([v]) => v !== "NO_SE" && !aqui.has(v));
    distribuidora.replaceChildren(...generales);
    if (cerca.length) distribuidora.append(grupo("En tu comuna", cerca));
    distribuidora.append(grupo(cerca.length ? "Otras" : "Distribuidoras", resto));
    distribuidora.value = elegida;
  }

  function mostrarTarifas() {
    const elegida = tarifa.value;
    const posibles = datos.tarifas.filter((t) =>
      (distribuidora.value === "NO_SE" || t.empresa === distribuidora.value) &&
      (opcion.value === "NO_SE" || t.codigo === opcion.value));
    const vacia = posibles.length ? "Sin elegir" : "No hay tarifas cargadas para estos datos";
    tarifa.replaceChildren(new Option(vacia, ""), ...posibles.map((t) => new Option(t.texto, t.id)));
    if (posibles.some((t) => String(t.id) === elegida)) tarifa.value = elegida;
    else if (posibles.length === 1 && distribuidora.value !== "NO_SE" && opcion.value !== "NO_SE") tarifa.value = posibles[0].id;

    const actual = datos.empresas.find((e) => e.codigo === distribuidora.value);
    if (!actual && datos.empresas.length > 1) ayuda.textContent = `En tu comuna: ${datos.empresas.map((e) => e.nombre).join(", ")}. Tu boleta dice cuál te atiende.`;
    else ayuda.textContent = "";
  }

  async function buscar() {
    const numero = ++pedido;
    try {
      const respuesta = await fetch(`${form.dataset.opciones}?${new URLSearchParams({ comuna: comuna.value })}`);
      if (!respuesta.ok || numero !== pedido) return;
      const nuevos = await respuesta.json();
      if (numero !== pedido) return;
      datos = nuevos;
      mostrarEmpresas();
      mostrarTarifas();
    } catch { /* Sin conexión se conservan las opciones que ya estaban. */ }
  }

  comuna.addEventListener("change", buscar);
  distribuidora.addEventListener("change", mostrarTarifas);
  opcion.addEventListener("change", mostrarTarifas);
  if (comuna.value) buscar();
})();
