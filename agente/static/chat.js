"use strict";

// Chat de prueba del agente. Cada cambio de cliente o "Nueva conversación"
// genera otro identificador, así que el agente arranca sin historial.

const MENSAJES_DE_ERROR = {
  red: "No pudimos conectar con el asistente. Revise que el servicio esté en marcha e intente de nuevo.",
  interno: "No pudimos responder en este momento. Intente de nuevo en unos segundos.",
  invalido: "El mensaje no se pudo enviar. Revise que no supere los 2000 caracteres.",
  clientes: "No se pudo cargar la lista de clientes. Recargue la página cuando el servicio esté en marcha.",
  demora: "El asistente tardó demasiado en responder. Intente de nuevo.",
};
const TEXTO_ESCRIBIENDO = "El asistente está respondiendo…";
const DEMORA_DEL_INDICADOR_MS = 400;
const TIEMPO_MAXIMO_MS = 90_000;

const elementos = {
  cliente: document.getElementById("cliente"),
  situacion: document.getElementById("situacion"),
  estado: document.getElementById("estado-conversacion"),
  nueva: document.getElementById("nueva"),
  contenedor: document.getElementById("contenedor-mensajes"),
  lista: document.getElementById("mensajes"),
  vacio: document.getElementById("vacio"),
  escribiendo: document.getElementById("escribiendo"),
  aviso: document.getElementById("aviso"),
  formulario: document.getElementById("formulario"),
  mensaje: document.getElementById("mensaje"),
  enviar: document.getElementById("enviar"),
};

let clientes = [];
let conversacionId = "";
let pedidoEnCurso = null;

function nuevoIdentificador() {
  if (window.crypto && typeof window.crypto.randomUUID === "function") {
    return window.crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  window.crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

function clienteActual() {
  return clientes.find((c) => c.cliente_id === elementos.cliente.value);
}

// El aviso y el indicador quedan siempre en la página y solo cambia su texto,
// así los lectores de pantalla los anuncian.
function mostrarAviso(texto) {
  elementos.aviso.textContent = texto;
}

function ocultarAviso() {
  elementos.aviso.textContent = "";
}

function mostrarEscribiendo(visible) {
  elementos.escribiendo.textContent = visible ? TEXTO_ESCRIBIENDO : "";
}

function agregarMensaje(autor, texto) {
  const item = document.createElement("li");
  item.className = `mensaje mensaje--${autor}`;
  const quien = document.createElement("span");
  quien.className = "mensaje__autor";
  quien.textContent = autor === "cliente" ? "Usted" : "Asistente";
  const cuerpo = document.createElement("p");
  cuerpo.className = "mensaje__texto";
  cuerpo.textContent = texto;
  item.append(quien, cuerpo);
  elementos.lista.append(item);
  elementos.vacio.hidden = true;
  elementos.contenedor.scrollTop = elementos.contenedor.scrollHeight;
  return item;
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
  elementos.lista.replaceChildren();
  elementos.vacio.hidden = false;
  mostrarEscribiendo(false);
  elementos.enviar.disabled = !clienteActual();
  ocultarAviso();
  const cliente = clienteActual();
  if (!cliente) mostrarAviso(MENSAJES_DE_ERROR.clientes);
  elementos.situacion.textContent = cliente ? cliente.situacion : "";
  elementos.estado.textContent = cliente
    ? `Conversación nueva con ${cliente.nombre}`
    : "Conversación nueva";
}

async function cargarClientes() {
  try {
    const respuesta = await fetch("/api/clientes");
    if (!respuesta.ok) throw new Error(String(respuesta.status));
    clientes = await respuesta.json();
  } catch {
    elementos.cliente.replaceChildren(new Option("Sin clientes"));
    clientes = [];
    elementos.enviar.disabled = true;
    mostrarAviso(MENSAJES_DE_ERROR.clientes);
    return;
  }
  elementos.cliente.replaceChildren(
    ...clientes.map((c) => new Option(c.nombre, c.cliente_id)),
  );
  elementos.cliente.disabled = false;
  empezarConversacion();
}

async function textoDeError(respuesta) {
  if (respuesta.status === 429) {
    try {
      const cuerpo = await respuesta.json();
      return cuerpo.error.mensaje;
    } catch {
      return "Se alcanzó el máximo de mensajes por minuto. Espere un momento.";
    }
  }
  if (respuesta.status === 422) return MENSAJES_DE_ERROR.invalido;
  return MENSAJES_DE_ERROR.interno;
}

async function enviar(texto) {
  const cliente = clienteActual();
  if (!cliente) {
    mostrarAviso(MENSAJES_DE_ERROR.clientes);
    return;
  }
  ocultarAviso();
  const burbuja = agregarMensaje("cliente", texto);
  elementos.mensaje.value = "";
  elementos.mensaje.focus();
  elementos.enviar.disabled = true;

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
    if (!elementos.lista.children.length) elementos.vacio.hidden = false;
    const escrito = elementos.mensaje.value;
    elementos.mensaje.value = escrito ? `${texto}\n${escrito}` : texto;
    mostrarAviso(aviso);
  };

  try {
    const respuesta = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        cliente_id: cliente.cliente_id,
        conversacion_id: conversacionId,
        mensaje: texto,
      }),
      signal: control.signal,
    });
    if (respuesta.ok) {
      const cuerpo = await respuesta.json();
      agregarMensaje("asistente", cuerpo.respuesta);
    } else {
      devolverMensaje(await textoDeError(respuesta));
    }
  } catch (error) {
    if (vencido) devolverMensaje(MENSAJES_DE_ERROR.demora);
    else if (error.name !== "AbortError") devolverMensaje(MENSAJES_DE_ERROR.red);
  } finally {
    clearTimeout(indicador);
    clearTimeout(limite);
    if (pedidoEnCurso === control) {
      pedidoEnCurso = null;
      mostrarEscribiendo(false);
      elementos.enviar.disabled = false;
    }
  }
}

elementos.formulario.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const texto = elementos.mensaje.value.trim();
  if (!texto || pedidoEnCurso) {
    elementos.mensaje.focus();
    return;
  }
  enviar(texto);
});

elementos.mensaje.addEventListener("keydown", (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
    evento.preventDefault();
    elementos.formulario.requestSubmit();
  }
});

elementos.cliente.addEventListener("change", empezarConversacion);

elementos.nueva.addEventListener("click", () => {
  empezarConversacion();
  elementos.mensaje.focus();
});

cargarClientes();
