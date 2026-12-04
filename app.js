/* Mejoras progresivas del sitio: el sitio funciona sin JavaScript; esto solo agrega comodidad
   (confirmaciones, mostrar contraseña, filtros, precios sugeridos en vivo y búsqueda de clientes). */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  document.documentElement.classList.add("js");

  const menu = $("#menu-boton");
  menu?.addEventListener("click", () => {
    const abierto = document.body.classList.toggle("menu-abierto");
    menu.setAttribute("aria-expanded", abierto);
  });

  const dialogo = $("#confirmar");
  $$("form[data-confirmar]").forEach((form) => form.addEventListener("submit", (e) => {
    if (form.dataset.confirmado || !dialogo?.showModal) return;
    e.preventDefault();
    $("#confirmar-texto").textContent = form.dataset.confirmar;
    $("#confirmar-boton").textContent = form.dataset.boton || "Confirmar";
    dialogo.returnValue = "";
    dialogo.onclose = () => {
      if (dialogo.returnValue !== "si") return;
      form.dataset.confirmado = "1";
      form.requestSubmit();
    };
    dialogo.showModal();
  }));

  $$("[data-ver-clave]").forEach((boton) => boton.addEventListener("click", () => {
    const campo = document.getElementById(boton.dataset.verClave);
    const ver = campo.type === "password";
    campo.type = ver ? "text" : "password";
    boton.textContent = ver ? "Ocultar" : "Mostrar";
    boton.setAttribute("aria-pressed", ver);
  }));

  $$("input[maxlength]:not([type=password]):not([type=number]):not([type=search]):not([data-tarjeta]), textarea[maxlength]")
    .filter((campo) => Number(campo.maxLength) >= 20 && !campo.closest(".clave"))
    .forEach((campo) => {
      const contador = document.createElement("span");
      contador.className = "contador";
      contador.setAttribute("aria-live", "polite");
      const contar = () => {
        contador.textContent = `${campo.value.length}/${campo.maxLength}`;
        contador.classList.toggle("contador--lleno", campo.value.length >= campo.maxLength);
      };
      campo.insertAdjacentElement("afterend", contador);
      campo.addEventListener("input", contar);
      contar();
    });

  $$("[data-tarjeta]").forEach((campo) => campo.addEventListener("input", () => {
    const digitos = campo.value.replace(/\D/g, "").slice(0, 19);
    campo.value = digitos.replace(/(\d{4})(?=\d)/g, "$1 ");
  }));

  $$("[data-vencimiento]").forEach((campo) => campo.addEventListener("input", () => {
    const digitos = campo.value.replace(/\D/g, "").slice(0, 4);
    campo.value = digitos.length > 2 ? `${digitos.slice(0, 2)}/${digitos.slice(2)}` : digitos;
  }));

  $$("[data-imprimir]").forEach((b) => b.addEventListener("click", () => window.print()));

  // Al elegir una categoría o una marca en una lista, el filtro se aplica sin pulsar «Buscar».
  $$("select[data-enviar]").forEach((s) => s.addEventListener("change", () => s.form.requestSubmit()));

  const conPrecios = $("form[data-precios]");
  if (conPrecios) {
    const costo = $("#costo", conPrecios), categoria = $("#categoria", conPrecios), caja = $("#precios");
    let espera;
    const actualizar = () => {
      clearTimeout(espera);
      espera = setTimeout(async () => {
        const elegido = $("input[name=opcion]:checked", conPrecios)?.value || "";
        const r = await fetch(`${conPrecios.dataset.precios}?${new URLSearchParams({ costo: costo.value, categoria: categoria.value, opcion: elegido })}`);
        if (r.ok) caja.innerHTML = await r.text();
      }, 250);
    };
    costo.addEventListener("input", actualizar);
    categoria.addEventListener("change", actualizar);
  }

  const promedio = $("form[data-promedio]");
  if (promedio) {
    const { stock, costo, precio } = Object.fromEntries(Object.entries(promedio.dataset).map(([k, v]) => [k, Number(v)]));
    const cantidad = $("#cantidad", promedio), nuevo = $("#costo", promedio), salida = $("#promedio");
    const soles = (c) => `S/ ${(c / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    const calcular = () => {
      const n = Number(cantidad.value), c = Math.round(Number(nuevo.value.replace(/^S\/\s*/i, "")) * 100);
      if (!(n > 0 && c > 0)) return (salida.hidden = true);
      const resultado = Math.round((stock * costo + n * c) / (stock + n));
      salida.hidden = false;
      salida.textContent = `Quedarán ${stock + n} unidades con un costo promedio de ${soles(resultado)}.` +
        (resultado >= precio ? " Con ese costo, el precio actual daría pérdida: el sistema le pedirá uno nuevo." : "");
    };
    cantidad.addEventListener("input", calcular);
    nuevo.addEventListener("input", calcular);
  }

  // Al cambiar entre DNI y RUC se ajustan la etiqueta y los límites: 8 u 11 dígitos en el documento,
  // y el máximo de caracteres del nombre (persona o razón social), con su contador.
  const ajustarDocumento = (form) => {
    const marcado = $("input[name=tipo]:checked", form);
    const dni = !marcado || marcado.value === "DNI";
    const etiqueta = $("label[data-dni]", form);
    if (etiqueta) etiqueta.textContent = dni ? etiqueta.dataset.dni : etiqueta.dataset.ruc;
    const numero = $("#numero", form);
    if (numero) numero.maxLength = dni ? 8 : 11;
    const nombre = $("input[data-max-dni]", form);
    if (nombre) {
      nombre.maxLength = Number(dni ? nombre.dataset.maxDni : nombre.dataset.maxRuc);
      nombre.dispatchEvent(new Event("input"));
    }
  };

  $$("form[data-registro], form.formulario-entrar").forEach((form) => {
    if (!$("input[name=tipo]", form)) return;
    const rotular = () => ajustarDocumento(form);
    $$("input[name=tipo]", form).forEach((r) => r.addEventListener("change", rotular));
    rotular();
  });

  $$("form[data-buscar-cliente]").forEach((form) => {
    const numero = $("#numero", form), estado = $("#cliente-estado", form), nuevo = $("#cliente-nuevo", form);
    const nombre = $("#nombre", form);
    const tipo = () => $("input[name=tipo]:checked", form).value;
    const textoInicial = estado.textContent;
    const rotular = () => ajustarDocumento(form);
    const buscar = async () => {
      rotular();
      if (!numero.value.trim()) {
        estado.textContent = textoInicial;
        nuevo.hidden = !nombre.value;
        return;
      }
      const r = await fetch(`${form.dataset.buscarCliente}?${new URLSearchParams({ tipo: tipo(), numero: numero.value })}`);
      if (!r.ok) return;
      const d = await r.json();
      estado.classList.toggle("bloqueado", !d.valido);
      estado.textContent = !d.valido ? d.mensaje : d.encontrado ? `Cliente registrado: ${d.nombre}.` : "Cliente nuevo: escriba sus datos para registrarlo.";
      nuevo.hidden = d.valido && d.encontrado;
      if (d.valido && !d.encontrado) nombre.focus();
    };
    nuevo.hidden = !nombre.value;
    rotular();
    numero.addEventListener("change", buscar);
    $$("input[name=tipo]", form).forEach((r) => r.addEventListener("change", buscar));
    if (numero.value) buscar();
  });
})();
