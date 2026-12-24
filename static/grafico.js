// Muestra el valor de cada hora al pasar el cursor, tocar o usar las flechas.
(() => {
  const caja = document.querySelector("[data-grafico]");
  if (!caja) return;
  const datos = JSON.parse(document.getElementById("datos-grafico").textContent);
  const inicio = new Date(caja.dataset.inicio);
  const guia = caja.querySelector(".guia");
  const lectura = document.getElementById("lectura-grafico");
  if (!datos.length) return;
  let actual = datos.length - 1;
  const numero = (n) => n.toLocaleString("es-CL", { maximumFractionDigits: 3 });

  function mostrar(i) {
    actual = Math.max(0, Math.min(datos.length - 1, i));
    const [hora, real, base] = datos[actual];
    const fecha = new Date(inicio);
    fecha.setHours(fecha.getHours() + hora);
    guia.hidden = false;
    guia.style.left = `${((hora + 0.5) / 168) * 100}%`;
    const cuando = fecha.toLocaleString("es-CL", { weekday: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
    lectura.textContent = `${cuando}: ${numero(real)} kWh. ` + (base === null ? "Sin referencia aún." : `Habitual: ${numero(base)} kWh.`);
  }
  caja.addEventListener("pointermove", (e) => {
    const r = caja.getBoundingClientRect();
    const hora = ((e.clientX - r.left) / r.width) * 168 - 0.5;
    let mejor = 0;
    datos.forEach((d, i) => { if (Math.abs(d[0] - hora) < Math.abs(datos[mejor][0] - hora)) mejor = i; });
    mostrar(mejor);
  });
  caja.addEventListener("focus", () => mostrar(actual));
  caja.addEventListener("keydown", (e) => {
    const paso = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (paso) { e.preventDefault(); mostrar(actual + paso); }
  });
})();
