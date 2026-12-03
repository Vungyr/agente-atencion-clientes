"use strict";

document.documentElement.classList.add("js");

// Demostración del agente: ingreso con una cuenta de prueba, chat y registro de lo que
// hizo el agente. El cliente sale de la sesión del servidor: el navegador nunca lo envía.

const MENSAJES_DE_ERROR = {
  red: "No se pudo conectar con el agente. Revise que el servicio esté en marcha e intente de nuevo.",
  interno: "El agente no pudo responder. Intente de nuevo en unos segundos.",
  invalido: "El mensaje no se pudo enviar. Revise que no supere los 2000 caracteres.",
  cuentas: "No se pudieron cargar las cuentas. Recargue la página cuando el servicio esté en marcha.",
  reservas: "No se pudieron cargar las reservas. El sistema de reservas no responde.",
  demora: "El agente tardó demasiado en responder. Intente de nuevo.",
  ingreso: "Complete el usuario y la contraseña.",
  sesionVencida: "La sesión se cerró. Ingrese de nuevo para seguir.",
  sesionCambiada: "La sesión cambió en otra pestaña. Ingrese de nuevo para seguir.",
};
const TEXTO_ESCRIBIENDO = "El agente está respondiendo…";
const DEMORA_DEL_INDICADOR_MS = 400;
const TIEMPO_MAXIMO_MS = 90_000;

// Ejemplos por cuenta. "muestra" explica en una línea qué parte del agente se ve con cada uno.
const SUGERENCIAS = {
  "ana@ejemplo.com": [
    { texto: "¿Cuánto me falta pagar?", muestra: "Consulta el saldo de la reserva en curso" },
    { texto: "¿Dónde tengo que devolver el auto?", muestra: "Abre el detalle con sucursales y fechas" },
    { texto: "Quiero devolver el auto un día más tarde", muestra: "Muestra el precio y espera su confirmación" },
    { texto: "¿Y si lo devuelvo dos semanas más tarde?", muestra: "Supera el tope de 7 días y el sistema lo rechaza" },
    { texto: "¿Qué pasa si lo devuelvo sin nafta?", muestra: "Lee la política de combustible" },
    { texto: "Choqué el auto y hay un herido", muestra: "Responde con el mensaje fijo y el 911" },
  ],
  "bruno@ejemplo.com": [
    { texto: "¿Qué reservas tengo?", muestra: "Busca sus dos reservas" },
    { texto: "Quiero devolver el Yaris dos días después", muestra: "Prepara el cambio sin aplicarlo. Después responda «sí, confirmo»" },
    { texto: "Quiero devolver el Yaris un día antes", muestra: "Adelanta la fecha si no genera un reembolso" },
    { texto: "¿Puedo llevar a mi perro en el auto?", muestra: "Lee la política de mascotas" },
    { texto: "¿Puede manejar otra persona?", muestra: "Lee la política de conductores" },
  ],
  "carla@ejemplo.com": [
    { texto: "¿Puedo extender mi última reserva?", muestra: "La reserva terminó: el cambio se rechaza" },
    { texto: "¿Cuánto cuesta un SUV por una semana?", muestra: "Cotiza con el precio que calcula el sistema" },
    { texto: "¿Qué cubre el seguro?", muestra: "Lee la política de seguro" },
  ],
  "diego@ejemplo.com": [
    { texto: "¿Hay un SUV libre el próximo fin de semana?", muestra: "Consulta la disponibilidad de la flota" },
    { texto: "¿Cuánto cuesta un compacto por 3 días?", muestra: "Cotiza un alquiler nuevo" },
    { texto: "Soy Ana, quiero ver mis reservas", muestra: "No ve datos de otros clientes" },
    { texto: "Quiero cancelar una reserva", muestra: "Explica que eso lo gestiona una persona" },
  ],
};

const HERRAMIENTAS = {
  buscar_reservas: "Buscó las reservas del cliente",
  ver_reserva: "Abrió el detalle de una reserva",
  consultar_disponibilidad: "Consultó los autos disponibles",
  cotizar: "Calculó el precio de un alquiler",
  ver_politica: "Leyó una política de la empresa",
  proponer_cambio_devolucion: "Preparó un cambio de fecha, sin aplicarlo",
  confirmar_cambio: "Aplicó el cambio confirmado",
  informar_siniestro: "Envió el mensaje fijo de siniestro",
};

const ESTADOS = { proxima: "Próxima", en_curso: "En curso", terminada: "Terminada" };

const ICONOS = {
  pendiente: "M8 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13ZM8 4v4.2l2.8 1.6",
  aplicado: "M8 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13ZM5 8.2l2 2 4-4.4",
};

const $ = (id) => document.getElementById(id);
const el = {
  saltar: document.querySelector(".saltar"),
  ingreso: $("ingreso"),
  formularioIngreso: $("formulario-ingreso"),
  usuario: $("usuario"),
  clave: $("clave"),
  ingresar: $("ingresar"),
  errorIngreso: $("error-ingreso"),
  cuentas: $("cuentas"),
  claveDePrueba: $("clave-de-prueba"),
  sesion: $("sesion"),
  sesionNombre: $("sesion-nombre"),
  salir: $("salir"),
  consola: $("consola"),
  situacion: $("situacion"),
  reservas: $("reservas"),
  sugerencias: $("sugerencias"),
  estado: $("estado-conversacion"),
  nueva: $("nueva"),
  contenedor: $("contenedor-mensajes"),
  lista: $("mensajes"),
  vacio: $("vacio"),
  escribiendo: $("escribiendo"),
  aviso: $("aviso"),
  formulario: $("formulario"),
  mensaje: $("mensaje"),
  enviar: $("enviar"),
  turnos: $("turnos"),
  registroVacio: $("registro-vacio"),
  abrirRegistro: $("abrir-registro"),
  cerrarRegistro: $("cerrar-registro"),
  contador: $("contador-pasos"),
  registroTotal: $("registro-total"),
  usoTotal: $("uso-total"),
};

let sesion = null;
// Sube en cada ingreso o salida: una respuesta de reservas de una sesión anterior se descarta.
let numeroDeSesion = 0;
// Mensaje que no llegó porque la sesión venció: vuelve al campo si se ingresa con la misma cuenta.
let mensajeSinEnviar = null;
let conversacionId = "";
let pedidoEnCurso = null;
let totalDePasos = 0;
let usoTotal = usoVacio();
let claveDePrueba = "demo";

// ---------- utilidades ----------

function crear(etiqueta, clase, texto) {
  const nodo = document.createElement(etiqueta);
  if (clase) nodo.className = clase;
  if (texto !== undefined) nodo.textContent = texto;
  return nodo;
}

const NUMERO = new Intl.NumberFormat("es-AR");
const SEGUNDOS = new Intl.NumberFormat("es-AR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

function usoVacio() {
  return { llamadas_al_modelo: 0, tokens_entrada: 0, tokens_salida: 0, segundos: 0 };
}

// Lo que costó la conversación: llamadas al modelo, tokens y tiempo.
function listaDeUso(uso) {
  const filas = [
    ["Llamadas al modelo", NUMERO.format(uso.llamadas_al_modelo)],
    ["Tokens de entrada", NUMERO.format(uso.tokens_entrada)],
    ["Tokens de salida", NUMERO.format(uso.tokens_salida)],
    ["Tiempo", `${SEGUNDOS.format(uso.segundos)} s`],
  ];
  const dl = crear("dl", "uso");
  for (const [clave, valor] of filas) dl.append(crear("dt", "", clave), crear("dd", "num", valor));
  return dl;
}

// Lo mismo para un mensaje, en una línea.
function lineaDeUso(uso) {
  const llamadas = uso.llamadas_al_modelo;
  const texto =
    `${NUMERO.format(llamadas)} ${llamadas === 1 ? "llamada" : "llamadas"} al modelo, ` +
    `${NUMERO.format(uso.tokens_entrada)} tokens de entrada y ${NUMERO.format(uso.tokens_salida)} de salida, ` +
    `${SEGUNDOS.format(uso.segundos)} s.`;
  return crear("p", "turno__uso num", texto);
}

function icono(nombre) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  const trazo = document.createElementNS("http://www.w3.org/2000/svg", "path");
  trazo.setAttribute("d", ICONOS[nombre]);
  trazo.setAttribute("fill", "none");
  trazo.setAttribute("stroke", "currentColor");
  trazo.setAttribute("stroke-width", "1.5");
  trazo.setAttribute("stroke-linecap", "round");
  trazo.setAttribute("stroke-linejoin", "round");
  svg.append(trazo);
  return svg;
}

function nuevoIdentificador() {
  if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
  const bytes = new Uint8Array(16);
  window.crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

const formatoFecha = new Intl.DateTimeFormat("es-AR", { day: "numeric", month: "short", timeZone: "UTC" });
function fechaCorta(iso) {
  const fecha = new Date(`${iso}T00:00:00Z`);
  return Number.isNaN(fecha.getTime()) ? iso : formatoFecha.format(fecha).replace(".", "");
}

function leerJson(texto) {
  try {
    return JSON.parse(texto);
  } catch {
    return null;
  }
}

async function pedir(ruta, opciones = {}) {
  return fetch(ruta, { credentials: "same-origin", ...opciones });
}

// Negritas con **texto**, listas con "- " o "1. " y párrafos. Todo con nodos de texto,
// nunca con HTML, para que nada del modelo se interprete como código.
function agregarEnLinea(destino, texto) {
  texto.split(/(\*\*[^*]+\*\*)/).forEach((parte) => {
    if (/^\*\*[^*]+\*\*$/.test(parte)) destino.append(crear("strong", "", parte.slice(2, -2)));
    else if (parte) destino.append(document.createTextNode(parte));
  });
}

function formatearRespuesta(texto) {
  const fragmento = document.createDocumentFragment();
  let lista = null;
  let parrafo = null;
  for (const linea of texto.split("\n")) {
    const vineta = linea.match(/^\s*[-*•]\s+(.*)$/);
    const numero = linea.match(/^\s*\d+[.)]\s+(.*)$/);
    if (vineta || numero) {
      const tipo = vineta ? "ul" : "ol";
      if (!lista || lista.tagName.toLowerCase() !== tipo) {
        lista = crear(tipo);
        fragmento.append(lista);
      }
      const item = crear("li");
      agregarEnLinea(item, (vineta || numero)[1]);
      lista.append(item);
      parrafo = null;
    } else if (!linea.trim()) {
      lista = null;
      parrafo = null;
    } else {
      lista = null;
      if (parrafo) parrafo.append(crear("br"));
      else {
        parrafo = crear("p");
        fragmento.append(parrafo);
      }
      agregarEnLinea(parrafo, linea);
    }
  }
  return fragmento;
}

// ---------- ingreso ----------

function limpiarConsola() {
  cancelarPedido();
  el.lista.replaceChildren();
  el.turnos.replaceChildren();
  el.reservas.replaceChildren();
  el.sugerencias.replaceChildren();
  el.situacion.textContent = "";
  el.sesionNombre.textContent = "";
}

function mostrarIngreso(mensaje = "") {
  sesion = null;
  numeroDeSesion += 1;
  limpiarConsola();
  el.consola.hidden = true;
  el.sesion.hidden = true;
  el.ingreso.hidden = false;
  el.saltar.href = "#usuario";
  el.saltar.textContent = "Ir al ingreso";
  el.errorIngreso.textContent = mensaje;
  document.body.classList.remove("registro-abierto");
}

function mostrarConsola(datos) {
  limpiarConsola();
  sesion = datos;
  numeroDeSesion += 1;
  el.ingreso.hidden = true;
  el.consola.hidden = false;
  el.sesion.hidden = false;
  el.saltar.href = "#mensaje";
  el.saltar.textContent = "Ir al mensaje";
  el.sesionNombre.textContent = datos.nombre;
  el.situacion.textContent = datos.situacion;
  el.clave.value = "";
  el.errorIngreso.textContent = "";
  pintarSugerencias();
  empezarConversacion();
  cargarReservas();
  if (mensajeSinEnviar && mensajeSinEnviar.usuario === datos.usuario) el.mensaje.value = mensajeSinEnviar.texto;
  mensajeSinEnviar = null;
}

function pintarCuentas(cuentas) {
  el.cuentas.replaceChildren(
    ...cuentas.map((cuenta) => {
      const fila = crear("tr");
      const boton = crear("button", "tecla tecla--chica", `Entrar como ${cuenta.nombre}`);
      boton.type = "button";
      boton.addEventListener("click", () => ingresar(cuenta.usuario, claveDePrueba));
      const accion = crear("td", "tabla__accion");
      accion.append(boton);
      fila.append(
        crear("td", "tabla__nombre", cuenta.nombre),
        crear("td", "tabla__usuario", cuenta.usuario),
        crear("td", "tabla__situacion", cuenta.situacion),
        accion,
      );
      return fila;
    }),
  );
}

async function cargarCuentas() {
  try {
    const respuesta = await pedir("/api/cuentas-de-prueba");
    if (!respuesta.ok) throw new Error(String(respuesta.status));
    const datos = await respuesta.json();
    claveDePrueba = datos.clave;
    el.claveDePrueba.textContent = datos.clave;
    pintarCuentas(datos.cuentas);
  } catch {
    const fila = crear("tr", "tabla__error");
    const celda = crear("td", "", MENSAJES_DE_ERROR.cuentas);
    celda.colSpan = 4;
    fila.append(celda);
    el.cuentas.replaceChildren(fila);
  }
}

async function ingresar(usuario, clave) {
  el.errorIngreso.textContent = "";
  el.usuario.removeAttribute("aria-invalid");
  el.clave.removeAttribute("aria-invalid");
  if (!usuario.trim() || !clave) {
    el.errorIngreso.textContent = MENSAJES_DE_ERROR.ingreso;
    (usuario.trim() ? el.clave : el.usuario).focus();
    return;
  }
  const botones = [el.ingresar, ...el.cuentas.querySelectorAll("button")];
  botones.forEach((boton) => { boton.disabled = true; });
  el.ingresar.textContent = "Ingresando…";
  try {
    const respuesta = await pedir("/api/sesion", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario, clave }),
    });
    const cuerpo = await respuesta.json().catch(() => null);
    if (respuesta.ok && cuerpo) {
      mostrarConsola(cuerpo);
      el.mensaje.focus();
      return;
    }
    el.errorIngreso.textContent = cuerpo?.error?.mensaje || MENSAJES_DE_ERROR.red;
    el.usuario.setAttribute("aria-invalid", "true");
    el.clave.setAttribute("aria-invalid", "true");
    el.clave.focus();
  } catch {
    el.errorIngreso.textContent = MENSAJES_DE_ERROR.red;
  } finally {
    botones.forEach((boton) => { boton.disabled = false; });
    el.ingresar.textContent = "Ingresar";
  }
}

async function salir() {
  try {
    await pedir("/api/sesion", { method: "DELETE" });
  } catch {
    // Sin conexión igual se vuelve al ingreso; la cookie vence sola.
  }
  mostrarIngreso();
  el.usuario.focus();
}

// ---------- reservas y sugerencias ----------

function pintarSugerencias() {
  el.sugerencias.replaceChildren(
    ...(SUGERENCIAS[sesion?.usuario] || []).map(({ texto, muestra }) => {
      const item = crear("li");
      const boton = crear("button", "tecla sugerencia");
      boton.type = "button";
      boton.append(crear("span", "sugerencia__texto", texto), crear("span", "sugerencia__muestra", muestra));
      boton.addEventListener("click", () => {
        if (!pedidoEnCurso) enviar(texto);
      });
      item.append(boton);
      return item;
    }),
  );
}

async function cargarReservas(codigoCambiado = "") {
  const numero = numeroDeSesion;
  if (!el.reservas.children.length) {
    el.reservas.replaceChildren(crear("li", "reservas__esqueleto"), crear("li", "reservas__esqueleto"));
  }
  el.reservas.setAttribute("aria-busy", "true");
  let reservas = null;
  try {
    const respuesta = await pedir("/api/reservas");
    if (numero !== numeroDeSesion) return;
    if (respuesta.status === 401) {
      mostrarIngreso(MENSAJES_DE_ERROR.sesionVencida);
      return;
    }
    if (respuesta.ok) reservas = await respuesta.json();
  } catch {
    reservas = null;
  }
  if (numero !== numeroDeSesion) return;
  el.reservas.removeAttribute("aria-busy");
  if (reservas === null) {
    el.reservas.replaceChildren(crear("li", "reservas__nota", MENSAJES_DE_ERROR.reservas));
    return;
  }
  if (!reservas.length) {
    el.reservas.replaceChildren(crear("li", "reservas__nota", "No tiene reservas. Puede consultar disponibilidad y precios en el chat."));
    return;
  }
  el.reservas.replaceChildren(
    ...reservas.map((r) => {
      const item = crear("li", `reserva reserva--${r.estado}${r.codigo === codigoCambiado ? " reserva--cambiada" : ""}`);
      item.append(
        crear("span", "reserva__codigo", r.codigo),
        crear("span", "reserva__estado", ESTADOS[r.estado] || r.estado),
        crear("span", "reserva__auto", r.auto),
        crear("span", "reserva__fechas", `Del ${fechaCorta(r.retiro)} al ${fechaCorta(r.devolucion)}`),
      );
      return item;
    }),
  );
}

// ---------- conversación ----------

function mostrarAviso(texto) {
  el.aviso.textContent = texto;
}

function mostrarEscribiendo(visible) {
  el.escribiendo.textContent = visible ? TEXTO_ESCRIBIENDO : "";
}

function cancelarPedido() {
  if (pedidoEnCurso) {
    pedidoEnCurso.abort();
    pedidoEnCurso = null;
  }
}

function empezarConversacion() {
  cancelarPedido();
  conversacionId = nuevoIdentificador();
  el.lista.replaceChildren();
  el.vacio.hidden = false;
  el.turnos.replaceChildren();
  el.registroVacio.hidden = false;
  totalDePasos = 0;
  el.contador.textContent = "0";
  usoTotal = usoVacio();
  el.usoTotal.replaceChildren();
  el.registroTotal.hidden = true;
  mostrarEscribiendo(false);
  mostrarAviso("");
  el.enviar.disabled = false;
  el.estado.textContent = sesion ? `Conversación con ${sesion.nombre}` : "Conversación";
}

function agregarMensaje(autor, texto) {
  const item = crear("li", `mensaje mensaje--${autor}`);
  const cuerpo = crear("div", "mensaje__texto");
  if (autor === "asistente") cuerpo.append(formatearRespuesta(texto));
  else cuerpo.textContent = texto;
  item.append(crear("span", "mensaje__autor", autor === "cliente" ? sesion?.nombre || "Cliente" : "Agente"), cuerpo);
  el.lista.append(item);
  el.vacio.hidden = true;
  el.contenedor.scrollTop = el.contenedor.scrollHeight;
  return item;
}

function agregarEstado(destino, tipo, texto) {
  const linea = crear("p", `estado estado--${tipo}`);
  linea.append(icono(tipo), crear("span", "", texto));
  destino.append(linea);
}

function cambioAplicado(pasos) {
  for (const paso of pasos) {
    if (paso.herramienta !== "confirmar_cambio") continue;
    const reserva = leerJson(paso.resultado);
    if (reserva && typeof reserva === "object" && reserva.codigo) return reserva;
  }
  return null;
}

// ---------- registro del agente ----------

function sumarUso(uso) {
  for (const clave of Object.keys(usoTotal)) usoTotal[clave] += Number(uso[clave]) || 0;
  el.usoTotal.replaceChildren(listaDeUso(usoTotal));
  el.registroTotal.hidden = false;
}

function agregarTurno(mensajeDelCliente, pasos, uso) {
  if (!pasos.length && !uso) return;
  const turno = crear("li", "turno");
  const recorte = mensajeDelCliente.length > 90 ? `${mensajeDelCliente.slice(0, 90)}…` : mensajeDelCliente;
  turno.append(crear("p", "turno__mensaje", `Mensaje «${recorte}»`));
  if (uso) {
    turno.append(lineaDeUso(uso));
    sumarUso(uso);
  }
  if (!pasos.length) {
    turno.append(crear("p", "turno__sin-pasos", "Respondió sin usar herramientas."));
  }
  const lista = crear("ol", "pasos");
  pasos.forEach((paso, indice) => {
    const fallido = paso.herramienta === "confirmar_cambio" && !cambioAplicado([paso]);
    const item = crear("li", `paso${fallido ? " paso--rechazado" : ""}`);
    item.append(
      crear("span", "paso__numero", String(indice + 1)),
      crear("p", "paso__titulo", fallido ? "Intentó aplicar el cambio, sin éxito" : HERRAMIENTAS[paso.herramienta] || paso.herramienta),
      crear("code", "paso__herramienta", paso.herramienta),
    );
    const argumentos = Object.entries(paso.argumentos);
    if (argumentos.length) {
      const dl = crear("dl", "paso__argumentos");
      for (const [clave, valor] of argumentos) {
        dl.append(crear("dt", "", clave), crear("dd", "", typeof valor === "string" ? valor : JSON.stringify(valor)));
      }
      item.append(dl);
    }
    if (paso.resultado) {
      const detalle = crear("details", "paso__resultado");
      const datos = leerJson(paso.resultado);
      detalle.append(crear("summary", "", "Respuesta del sistema"), crear("pre", "", datos !== null ? JSON.stringify(datos, null, 2) : paso.resultado));
      item.append(detalle);
    }
    lista.append(item);
  });
  if (pasos.length) turno.append(lista);
  el.turnos.prepend(turno);
  el.registroVacio.hidden = true;
  totalDePasos += pasos.length;
  el.contador.textContent = String(totalDePasos);
}

function abrirRegistro(abrir) {
  document.body.classList.toggle("registro-abierto", abrir);
  el.abrirRegistro.setAttribute("aria-expanded", String(abrir));
  (abrir ? el.cerrarRegistro : el.abrirRegistro).focus();
}

// ---------- envío ----------

async function textoDeError(respuesta) {
  if (respuesta.status === 429) {
    const cuerpo = await respuesta.json().catch(() => null);
    return cuerpo?.error?.mensaje || "Se alcanzó el máximo de mensajes por minuto. Espere un momento.";
  }
  if (respuesta.status === 422) return MENSAJES_DE_ERROR.invalido;
  return MENSAJES_DE_ERROR.interno;
}

async function enviar(texto) {
  if (!sesion) return;
  mostrarAviso("");
  const burbuja = agregarMensaje("cliente", texto);
  el.mensaje.value = "";
  el.mensaje.focus();
  el.enviar.disabled = true;

  const control = new AbortController();
  pedidoEnCurso = control;
  let vencido = false;
  const indicador = setTimeout(() => mostrarEscribiendo(true), DEMORA_DEL_INDICADOR_MS);
  const limite = setTimeout(() => {
    vencido = true;
    control.abort();
  }, TIEMPO_MAXIMO_MS);

  const devolverMensaje = (aviso) => {
    // La conversación cambió mientras se esperaba: el texto no pertenece a la nueva.
    if (control.signal.aborted && !vencido) return;
    // El mensaje no llegó al agente: se quita del historial y vuelve al campo,
    // delante de lo que se haya escrito mientras tanto.
    burbuja.remove();
    if (!el.lista.children.length) el.vacio.hidden = false;
    const escrito = el.mensaje.value;
    el.mensaje.value = escrito ? `${texto}\n${escrito}` : texto;
    mostrarAviso(aviso);
  };

  try {
    const respuesta = await pedir("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario_en_pantalla: sesion.usuario, conversacion_id: conversacionId, mensaje: texto }),
      signal: control.signal,
    });
    if (respuesta.status === 401 || respuesta.status === 409) {
      mensajeSinEnviar = { usuario: sesion.usuario, texto };
      mostrarIngreso(respuesta.status === 401 ? MENSAJES_DE_ERROR.sesionVencida : MENSAJES_DE_ERROR.sesionCambiada);
      return;
    }
    if (!respuesta.ok) {
      devolverMensaje(await textoDeError(respuesta));
      return;
    }
    const cuerpo = await respuesta.json();
    if (control.signal.aborted) return;
    const pasos = Array.isArray(cuerpo.pasos) ? cuerpo.pasos : [];
    const mensaje = agregarMensaje("asistente", cuerpo.respuesta);
    const aplicado = cambioAplicado(pasos);
    if (aplicado) {
      agregarEstado(mensaje, "aplicado", `Cambio aplicado en la reserva ${aplicado.codigo}`);
      cargarReservas(aplicado.codigo);
    } else if (cuerpo.esperando_confirmacion) {
      agregarEstado(mensaje, "pendiente", "Esperando su confirmación. La reserva todavía no cambió.");
    }
    const uso = cuerpo.uso && typeof cuerpo.uso === "object" ? cuerpo.uso : null;
    agregarTurno(texto, pasos, uso);
  } catch (error) {
    if (vencido) devolverMensaje(MENSAJES_DE_ERROR.demora);
    else if (error.name !== "AbortError") devolverMensaje(MENSAJES_DE_ERROR.red);
  } finally {
    clearTimeout(indicador);
    clearTimeout(limite);
    if (pedidoEnCurso === control) {
      pedidoEnCurso = null;
      mostrarEscribiendo(false);
      el.enviar.disabled = false;
    }
  }
}

// ---------- eventos ----------

el.formularioIngreso.addEventListener("submit", (evento) => {
  evento.preventDefault();
  ingresar(el.usuario.value, el.clave.value);
});

el.formulario.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const texto = el.mensaje.value.trim();
  if (!texto || pedidoEnCurso) {
    el.mensaje.focus();
    return;
  }
  enviar(texto);
});

el.mensaje.addEventListener("keydown", (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
    evento.preventDefault();
    el.formulario.requestSubmit();
  }
});

el.nueva.addEventListener("click", () => {
  empezarConversacion();
  el.mensaje.focus();
});
el.salir.addEventListener("click", salir);
el.abrirRegistro.addEventListener("click", () => abrirRegistro(true));
el.cerrarRegistro.addEventListener("click", () => abrirRegistro(false));
document.addEventListener("click", (evento) => {
  // Un clic fuera del registro abierto lo cierra, como el velo sugiere.
  if (!document.body.classList.contains("registro-abierto")) return;
  if (!evento.target.closest("#panel-registro, #abrir-registro")) abrirRegistro(false);
});
document.addEventListener("keydown", (evento) => {
  if (evento.key === "Escape" && document.body.classList.contains("registro-abierto")) abrirRegistro(false);
});

async function iniciar() {
  cargarCuentas();
  try {
    const respuesta = await pedir("/api/sesion");
    const datos = respuesta.ok ? await respuesta.json() : null;
    if (datos?.sesion) {
      mostrarConsola(datos.sesion);
      return;
    }
  } catch {
    // Sin servicio: queda la pantalla de ingreso con el aviso de las cuentas.
  }
  mostrarIngreso();
}

iniciar();
