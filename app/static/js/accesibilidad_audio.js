/**
 * Accesibilidad de audio y lectura (RF01, RF02, RF03).
 * - Lectura por voz (Web Speech API)
 * - Control de volumen, velocidad y tamano de texto
 * - Persistencia local de preferencias
 */
const STORAGE_KEY = "aj_preferencias_accesibilidad";

const TEXTO_CLASES = ["texto-normal", "texto-grande", "texto-extra"];
const TEXTO_NOMBRES = ["normal", "grande", "extra grande"];

const LIMITES = {
  volumenMin: 0.25,
  volumenMax: 1,
  volumenPaso: 0.25,
  velocidadMin: 0.5,
  velocidadMax: 2,
  tonoMin: 0.8,
  tonoMax: 1.6,
};

const VELOCIDADES = {
  lenta: { valor: 0.85, etiqueta: "lenta" },
  normal: { valor: 1.05, etiqueta: "normal" },
  rapida: { valor: 1.25, etiqueta: "rapida" },
};

const ConfigAudio = {
  volumen: 0.5,
  velocidad: 1.05,
  tono: 1.25,
  tamanoTexto: 0,
  ultimoTextoLeido:
    "Bienvenido a Aprende Jugando. Presiona Control para hablar, o elige Niño o Niña.",
};

const EstadoAudio = {
  descripcionEnCurso: false,
  vozToken: 0,
  audioActual: null,
  fetchActual: null,
  cacheVoz: new Map(),
  videoReproduciendo: false,
  evitarLecturaPorNavegacion: false,
  navegandoConMouse: false,
  ultimaVelocidad: null,
  ultimoBloquearNavegacion: false,
};
window.EstadoAudio = EstadoAudio;

const VozConfig = {
  voz: null,
  lista: [],
};

function clamp(valor, minimo, maximo) {
  return Math.min(maximo, Math.max(minimo, valor));
}

function redondear(valor) {
  return Math.round(valor * 100) / 100;
}

function velocidadParaVoz(opciones = {}) {
  const valor = opciones && typeof opciones.velocidad === "number"
    ? opciones.velocidad
    : ConfigAudio.velocidad;
  return clamp(valor, LIMITES.velocidadMin, LIMITES.velocidadMax);
}

function guardarPreferencias() {
  const preferencias = {
    volumen: ConfigAudio.volumen,
    velocidad: ConfigAudio.velocidad,
    tono: ConfigAudio.tono,
    tamanoTexto: ConfigAudio.tamanoTexto,
  };
  localStorage.setItem(STORAGE_KEY, JSON.stringify(preferencias));
}

function cargarPreferencias() {
  try {
    const guardadas = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    if (!guardadas) return;

    if (typeof guardadas.volumen === "number") {
      ConfigAudio.volumen = clamp(redondear(guardadas.volumen), LIMITES.volumenMin, LIMITES.volumenMax);
    }
    if (typeof guardadas.velocidad === "number") {
      const v = clamp(redondear(guardadas.velocidad), LIMITES.velocidadMin, LIMITES.velocidadMax);
      // Migra valor por defecto anterior (sonaba lento).
      ConfigAudio.velocidad = (v === 0.95) ? 1.05 : v;
    }
    if (typeof guardadas.tono === "number") {
      const tono = clamp(redondear(guardadas.tono), LIMITES.tonoMin, LIMITES.tonoMax);
      // Migra valor por defecto anterior.
      ConfigAudio.tono = (tono === 1.15) ? 1.25 : tono;
    }
    if (typeof guardadas.tamanoTexto === "number") {
      ConfigAudio.tamanoTexto = clamp(Math.round(guardadas.tamanoTexto), 0, TEXTO_CLASES.length - 1);
    }
  } catch (_error) {
    // Si hay datos corruptos, se usan valores por defecto.
  }
}

function elegirVozAmigable(voces) {
  const espanol = voces.filter((v) => (v.lang || "").toLowerCase().startsWith("es"));
  const candidatas = espanol.length ? espanol : voces;

  const puntuacion = (v) => {
    const nombre = `${v.name || ""} ${v.voiceURI || ""}`.toLowerCase();
    const lang = (v.lang || "").toLowerCase();
    let p = 0;

    if (lang.startsWith("es")) p += 10;
    if (lang === "es-mx" || lang === "es-us" || lang === "es-419" || lang === "es-co") p += 6;
    if (lang === "es-es") p += 3;

    // Voces que suelen sonar mas naturales/menos roboticas.
    if (nombre.includes("google")) p += 8;
    if (nombre.includes("natural") || nombre.includes("neural") || nombre.includes("online")) p += 8;

    // Nombres comunes en Windows con sonido claro y amable.
    if (nombre.includes("elvira")) p += 8;
    if (nombre.includes("dalia")) p += 8;
    if (nombre.includes("sabina")) p += 6;
    if (nombre.includes("paulina")) p += 5;
    if (nombre.includes("helena")) p += 4;
    if (nombre.includes("laura")) p += 4;
    if (nombre.includes("sofia")) p += 3;

    // Si hay alternativas, evitar voces de escritorio antiguas.
    if (nombre.includes("desktop") && candidatas.length > 1) p -= 2;
    if (v.localService === false) p += 1;

    return p;
  };

  return [...candidatas].sort((a, b) => puntuacion(b) - puntuacion(a))[0] || null;
}

function cargarVozAmigable() {
  if (!("speechSynthesis" in window)) return;
  const voces = window.speechSynthesis.getVoices() || [];
  if (!voces.length) return;
  VozConfig.lista = voces;
  VozConfig.voz = elegirVozAmigable(voces);
}

function asegurarVozLista() {
  if (!("speechSynthesis" in window)) return;
  cargarVozAmigable();
  if (!VozConfig._registrado) {
    VozConfig._registrado = true;
    window.speechSynthesis.addEventListener("voiceschanged", cargarVozAmigable);
  }
}

function anunciar(texto) {
  const anunciador = document.getElementById("anunciador-aria");
  if (anunciador) {
    anunciador.textContent = texto;
  }
}

function textoParaVoz(texto) {
  return (texto || "")
    .replace(/ñ/g, "__enie__")
    .replace(/Ñ/g, "__ENIE__")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/__enie__/g, "ñ")
    .replace(/__ENIE__/g, "Ñ");
}

function detenerVozActual() {
  EstadoAudio.vozToken++;
  EstadoAudio.descripcionEnCurso = false;
  EstadoAudio.evitarLecturaPorNavegacion = false;
  if (EstadoAudio.fetchActual) {
    try { EstadoAudio.fetchActual.abort(); } catch (_e) {}
    EstadoAudio.fetchActual = null;
  }
  if (EstadoAudio.audioActual) {
    try {
      EstadoAudio.audioActual.pause();
      EstadoAudio.audioActual.src = "";
    } catch (_e) {}
    EstadoAudio.audioActual = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

function hablarConNavegador(mensajeTexto, tokenActual, callbackAlTerminar, opciones) {
  if (!("speechSynthesis" in window)) {
    if (tokenActual === EstadoAudio.vozToken) {
      if (opciones.esDescripcion) EstadoAudio.descripcionEnCurso = false;
      if (callbackAlTerminar) callbackAlTerminar();
    }
    return;
  }

  asegurarVozLista();
  const mensaje = new SpeechSynthesisUtterance(textoParaVoz(mensajeTexto));
  if (VozConfig.voz) {
    mensaje.voice = VozConfig.voz;
    mensaje.lang = VozConfig.voz.lang || "es-ES";
  } else {
    mensaje.lang = "es-ES";
  }
  mensaje.volume = ConfigAudio.volumen;
  mensaje.rate = velocidadParaVoz(opciones);
  mensaje.pitch = clamp(ConfigAudio.tono, LIMITES.tonoMin, LIMITES.tonoMax);

  const finalizar = () => {
    if (tokenActual !== EstadoAudio.vozToken) return;
    if (opciones.esDescripcion) EstadoAudio.descripcionEnCurso = false;
    if (callbackAlTerminar) callbackAlTerminar();
  };

  mensaje.onend = finalizar;
  mensaje.onerror = finalizar;
  window.speechSynthesis.speak(mensaje);
}

async function hablarConServidor(mensajeTexto, tokenActual, callbackAlTerminar, opciones) {
  const velocidad = velocidadParaVoz(opciones);
  const clave = `${velocidad}|${ConfigAudio.tono}|${mensajeTexto}`;
  let blob = EstadoAudio.cacheVoz.get(clave);

  if (!blob) {
    const controlador = new AbortController();
    EstadoAudio.fetchActual = controlador;
    const respuesta = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: mensajeTexto,
        rate: velocidad,
        pitch: ConfigAudio.tono,
      }),
      signal: controlador.signal,
    });
    if (EstadoAudio.fetchActual === controlador) EstadoAudio.fetchActual = null;
    if (!respuesta.ok) throw new Error("tts http " + respuesta.status);

    blob = await respuesta.blob();
    if (blob && blob.size > 0) {
      EstadoAudio.cacheVoz.set(clave, blob);
      if (EstadoAudio.cacheVoz.size > 150) {
        const primera = EstadoAudio.cacheVoz.keys().next().value;
        EstadoAudio.cacheVoz.delete(primera);
      }
    }
  }

  if (tokenActual !== EstadoAudio.vozToken) return;
  if (!blob || blob.size === 0) throw new Error("audio vacio");

  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  audio.volume = ConfigAudio.volumen;
  EstadoAudio.audioActual = audio;

  const finalizar = () => {
    URL.revokeObjectURL(url);
    if (EstadoAudio.audioActual === audio) EstadoAudio.audioActual = null;
    if (tokenActual !== EstadoAudio.vozToken) return;
    if (opciones.esDescripcion) EstadoAudio.descripcionEnCurso = false;
    if (callbackAlTerminar) callbackAlTerminar();
  };

  audio.onended = finalizar;
  audio.onerror = () => {
    URL.revokeObjectURL(url);
    if (EstadoAudio.audioActual === audio) EstadoAudio.audioActual = null;
    if (tokenActual !== EstadoAudio.vozToken) return;
    // Fallback a voz del navegador si falla la reproduccion.
    hablarConNavegador(mensajeTexto, tokenActual, callbackAlTerminar, opciones);
  };

  await audio.play();
}

function hablar(texto, guardarComoUltimo = true, callbackAlTerminar = null, opciones = {}) {
  const alTerminar = () => {
    if (opciones.bloquearNavegacion) EstadoAudio.evitarLecturaPorNavegacion = false;
    if (callbackAlTerminar) callbackAlTerminar();
  };

  // No superponer la voz del sistema mientras se reproduce un video de leccion.
  if (EstadoAudio.videoReproduciendo && !opciones.forzarDuranteVideo) {
    alTerminar();
    return;
  }
  // Cualquier voz nueva interrumpe la anterior para evitar superposicion.
  detenerVozActual();
  const tokenActual = ++EstadoAudio.vozToken;
  EstadoAudio.descripcionEnCurso = Boolean(opciones.esDescripcion);

  const mensajeTexto = (texto || "").trim();
  if (!mensajeTexto) {
    EstadoAudio.descripcionEnCurso = false;
    alTerminar();
    return;
  }

  if (guardarComoUltimo) {
    ConfigAudio.ultimoTextoLeido = mensajeTexto;
  }
  EstadoAudio.ultimaVelocidad = velocidadParaVoz(opciones);
  EstadoAudio.ultimoBloquearNavegacion = Boolean(opciones.bloquearNavegacion);

  anunciar(mensajeTexto);

  // Mientras se escucha una respuesta o una explicacion, el mouse no debe leer otros controles.
  if (opciones.bloquearNavegacion) EstadoAudio.evitarLecturaPorNavegacion = true;

  // Voz unica del sistema (servidor). Si falla, usa voz del navegador.
  hablarConServidor(mensajeTexto, tokenActual, alTerminar, opciones).catch(() => {
    if (tokenActual !== EstadoAudio.vozToken) return;
    hablarConNavegador(mensajeTexto, tokenActual, alTerminar, opciones);
  });
}

function porcentajeVolumen() {
  return Math.round(ConfigAudio.volumen * 100);
}

function actualizarTextoBotonVolumen() {
  const btnVolumen = document.getElementById("btn-volumen");
  if (btnVolumen) {
    btnVolumen.setAttribute(
      "data-descripcion",
      `Control de volumen. Volumen actual al ${porcentajeVolumen()} por ciento.`
    );
  }
}

function actualizarTextoBotonVelocidad() {
  const btnVelocidad = document.getElementById("btn-velocidad");
  if (!btnVelocidad) return;

  const actual = Object.values(VELOCIDADES).find((item) => item.valor === ConfigAudio.velocidad);
  const etiqueta = actual ? actual.etiqueta : "normal";
  btnVelocidad.setAttribute(
    "data-descripcion",
    `Control de velocidad de voz. Velocidad actual ${etiqueta}.`
  );
}

function subirVolumen() {
  if (ConfigAudio.volumen >= LIMITES.volumenMax) {
    hablar("El volumen ya esta al maximo, 100 por ciento.");
    return;
  }
  ConfigAudio.volumen = clamp(redondear(ConfigAudio.volumen + LIMITES.volumenPaso), LIMITES.volumenMin, LIMITES.volumenMax);
  actualizarTextoBotonVolumen();
  guardarPreferencias();
  hablar(`Volumen subido al ${porcentajeVolumen()} por ciento.`);
}

function bajarVolumen() {
  if (ConfigAudio.volumen <= LIMITES.volumenMin) {
    hablar("El volumen ya esta en el minimo audible, 25 por ciento.");
    return;
  }
  ConfigAudio.volumen = clamp(redondear(ConfigAudio.volumen - LIMITES.volumenPaso), LIMITES.volumenMin, LIMITES.volumenMax);
  actualizarTextoBotonVolumen();
  guardarPreferencias();
  hablar(`Volumen bajado al ${porcentajeVolumen()} por ciento.`);
}

function establecerVelocidad(modo) {
  const seleccion = VELOCIDADES[modo] || VELOCIDADES.normal;
  ConfigAudio.velocidad = seleccion.valor;
  actualizarTextoBotonVelocidad();
  guardarPreferencias();
  hablar(`Audiodescripcion ${seleccion.etiqueta} activada.`);
}

function subirVelocidad() {
  const orden = ["lenta", "normal", "rapida"];
  const actual = orden.findIndex((modo) => VELOCIDADES[modo].valor === ConfigAudio.velocidad);
  const indice = actual === -1 ? 1 : actual;
  if (indice >= orden.length - 1) {
    hablar("La velocidad ya esta en la mas rapida.");
    return;
  }
  establecerVelocidad(orden[indice + 1]);
}

function bajarVelocidad() {
  const orden = ["lenta", "normal", "rapida"];
  const actual = orden.findIndex((modo) => VELOCIDADES[modo].valor === ConfigAudio.velocidad);
  const indice = actual === -1 ? 1 : actual;
  if (indice <= 0) {
    hablar("La velocidad ya esta en la mas lenta.");
    return;
  }
  establecerVelocidad(orden[indice - 1]);
}

function aplicarClaseTamano() {
  document.body.classList.remove(...TEXTO_CLASES);
  document.body.classList.add(TEXTO_CLASES[ConfigAudio.tamanoTexto]);

  const btnTamano = document.getElementById("btn-tamano-texto");
  const nombre = TEXTO_NOMBRES[ConfigAudio.tamanoTexto];
  if (btnTamano) {
    btnTamano.setAttribute("data-descripcion", `Cambiar tamano del texto. Tamano actual ${nombre}.`);
  }
  return nombre;
}

function aumentarTamanoTexto() {
  if (ConfigAudio.tamanoTexto >= TEXTO_CLASES.length - 1) {
    hablar("La letra ya esta en el tamano mas grande.");
    return;
  }
  ConfigAudio.tamanoTexto += 1;
  const nombre = aplicarClaseTamano();
  guardarPreferencias();
  hablar(`Letra aumentada a tamano ${nombre}.`);
}

function disminuirTamanoTexto() {
  if (ConfigAudio.tamanoTexto <= 0) {
    hablar("La letra ya esta en el tamano normal.");
    return;
  }
  ConfigAudio.tamanoTexto -= 1;
  const nombre = aplicarClaseTamano();
  guardarPreferencias();
  hablar(`Letra reducida a tamano ${nombre}.`);
}

function restablecerTamanoTexto() {
  ConfigAudio.tamanoTexto = 0;
  const nombre = aplicarClaseTamano();
  guardarPreferencias();
  hablar(`Letra en tamano ${nombre}.`);
}

function obtenerDescripcionElemento(elemento) {
  return (elemento.getAttribute("data-descripcion") || elemento.getAttribute("aria-label") || "").trim();
}

window.detenerVozActual = detenerVozActual;

function describirPantalla() {
  const contenedor = document.querySelector("main [data-descripcion-pantalla]") || document.querySelector("main");
  const descripcionPersonalizada = contenedor ? contenedor.getAttribute("data-descripcion-pantalla") : "";

  if (descripcionPersonalizada) {
    hablar(descripcionPersonalizada, true, null, { esDescripcion: true });
    return;
  }

  const partes = [];
  const titulo = document.querySelector("main h1, main h2");
  if (titulo) {
    partes.push(`Estas en: ${titulo.textContent.trim()}.`);
  }

  const descripciones = Array.from(document.querySelectorAll("main [data-descripcion]"))
    .map(obtenerDescripcionElemento)
    .filter(Boolean);

  const unicas = [...new Set(descripciones)].slice(0, 8);
  if (unicas.length > 0) {
    partes.push(unicas.join(" "));
  } else {
    partes.push("Usa la barra inferior para ajustar volumen, velocidad, tamano de texto o activar comandos de voz.");
  }

  hablar(partes.join(" "), true, null, { esDescripcion: true });
}

function leerElementoPorFoco(elemento) {
  // Evita superposicion: ni la descripcion de pantalla ni una explicacion deben cortarse.
  if (EstadoAudio.descripcionEnCurso || EstadoAudio.evitarLecturaPorNavegacion || EstadoAudio.navegandoConMouse) return;
  const texto = obtenerDescripcionElemento(elemento);
  if (!texto) return;
  hablar(texto);
}

function configurarLecturaPorFoco() {
  const elementos = document.querySelectorAll("[data-descripcion]");
  elementos.forEach((elemento) => {
    // Las opciones ya se leen con "Escuchar pregunta" y con el foco; leerlas al pasar el mouse
    // provocaba una voz suelta justo antes de la respuesta.
    if (!elemento.classList.contains("btn-opcion")) {
      elemento.addEventListener("mouseenter", () => leerElementoPorFoco(elemento));
    }
    elemento.addEventListener("mousedown", () => { EstadoAudio.navegandoConMouse = true; });
    elemento.addEventListener("mouseup", () => { EstadoAudio.navegandoConMouse = false; });
    elemento.addEventListener("mouseleave", () => { EstadoAudio.navegandoConMouse = false; });
    elemento.addEventListener("focus", () => leerElementoPorFoco(elemento));
  });
}

function configurarControles() {
  const btnVolumen = document.getElementById("btn-volumen");
  if (btnVolumen) {
    btnVolumen.addEventListener("click", () => {
      ConfigAudio.volumen = ConfigAudio.volumen >= LIMITES.volumenMax
        ? LIMITES.volumenMin
        : clamp(redondear(ConfigAudio.volumen + LIMITES.volumenPaso), LIMITES.volumenMin, LIMITES.volumenMax);
      actualizarTextoBotonVolumen();
      guardarPreferencias();
      hablar(`Volumen al ${porcentajeVolumen()} por ciento.`);
    });
  }

  const btnVelocidad = document.getElementById("btn-velocidad");
  if (btnVelocidad) {
    const modos = ["normal", "rapida", "lenta"];
    let indiceModo = Math.max(0, modos.findIndex((modo) => VELOCIDADES[modo].valor === ConfigAudio.velocidad));
    btnVelocidad.addEventListener("click", () => {
      indiceModo = (indiceModo + 1) % modos.length;
      establecerVelocidad(modos[indiceModo]);
    });
  }

  const btnTamano = document.getElementById("btn-tamano-texto");
  if (btnTamano) {
    btnTamano.addEventListener("click", () => {
      ConfigAudio.tamanoTexto = (ConfigAudio.tamanoTexto + 1) % TEXTO_CLASES.length;
      const nombre = aplicarClaseTamano();
      guardarPreferencias();
      hablar(`Tamano de texto ${nombre}.`);
    });
  }
}

function anunciarMensajesFlash() {
  const flashes = Array.from(document.querySelectorAll(".mensaje-flash, .mensaje-error, .mensaje-exito"));
  if (flashes.length === 0) return;
  const texto = flashes
    .map((el) => (el.textContent || "").trim())
    .filter(Boolean)
    .join(". ");
  if (!texto) return;
  setTimeout(() => {
    if (!EstadoAudio.descripcionEnCurso && !EstadoAudio.evitarLecturaPorNavegacion) {
      hablar(texto);
    }
  }, 350);
}

async function precargarVocesPantalla() {
  const textos = Array.from(document.querySelectorAll("[data-descripcion]"))
    .map(obtenerDescripcionElemento)
    .filter(Boolean);
  const unicos = [...new Set(textos)].slice(0, 20);
  for (const texto of unicos) {
    const clave = `${ConfigAudio.velocidad}|${ConfigAudio.tono}|${texto}`;
    if (EstadoAudio.cacheVoz.has(clave)) continue;
    try {
      const respuesta = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: texto, rate: ConfigAudio.velocidad, pitch: ConfigAudio.tono }),
      });
      if (!respuesta.ok) continue;
      const blob = await respuesta.blob();
      if (blob && blob.size > 0) {
        EstadoAudio.cacheVoz.set(clave, blob);
      }
    } catch (_e) {
      // Si falla la precarga, se intentara al momento de hablar.
      break;
    }
  }
}

document.addEventListener("DOMContentLoaded", () => {
  cargarPreferencias();
  asegurarVozLista();
  aplicarClaseTamano();
  actualizarTextoBotonVolumen();
  actualizarTextoBotonVelocidad();
  configurarLecturaPorFoco();
  configurarControles();
  anunciarMensajesFlash();
  setTimeout(() => { precargarVocesPantalla(); }, 800);
});
