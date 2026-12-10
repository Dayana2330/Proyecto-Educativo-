/**
 * Comandos de voz (RF04).
 * Activa el micrófono con el botón o la barra espaciadora y ejecuta comandos
 * básicos sin cambiar el diseño de la interfaz.
 */

function emitirTonoEscucha() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;

    const audioCtx = new AudioCtx();
    const oscilador = audioCtx.createOscillator();
    const ganancia = audioCtx.createGain();

    oscilador.type = "sine";
    oscilador.frequency.setValueAtTime(520, audioCtx.currentTime);
    ganancia.gain.setValueAtTime(0.15, audioCtx.currentTime);
    ganancia.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 0.25);

    oscilador.connect(ganancia);
    ganancia.connect(audioCtx.destination);
    oscilador.start();
    oscilador.stop(audioCtx.currentTime + 0.25);
  } catch (_error) {
    // Si el navegador bloquea AudioContext, continúa sin tono.
  }
}

function normalizarComando(texto) {
  return (texto || "")
    .toLowerCase()
    .trim()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

function esCampoDeTexto(elemento) {
  if (!elemento) return false;
  const etiqueta = elemento.tagName;
  return etiqueta === "INPUT" || etiqueta === "TEXTAREA" || elemento.isContentEditable;
}

function navegarA(ruta, mensaje) {
  hablar(mensaje);
  setTimeout(() => {
    window.location.href = ruta;
  }, 1200);
}

function obtenerCampoNombre() {
  return document.getElementById("nombre");
}

function limpiarNombreDictado(texto) {
  return (texto || "")
    .replace(/^(mi nombre es|me llamo|soy|nombre)\s+/i, "")
    .replace(/[.,;:!?¡¿]+$/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

function escribirNombreDictado(textoOriginal) {
  const campo = obtenerCampoNombre();
  if (!campo) return false;

  const nombre = limpiarNombreDictado(textoOriginal);
  if (!nombre) return false;

  campo.value = nombre;
  campo.focus();
  hablar(`Nombre escrito: ${nombre}. Si está bien, di ingresar o presiona el botón ingresar.`);
  return true;
}

function procesarComandoVoz(comando, textoOriginal) {
  const mencionaTexto =
    comando.includes("letra") ||
    comando.includes("letras") ||
    comando.includes("texto") ||
    comando.includes("palabras");

  if (mencionaTexto && (comando.includes("aumentar") || comando.includes("agrandar") || comando.includes("grande") || comando.includes("subir") || comando.includes("mas"))) {
    aumentarTamanoTexto();
    return;
  }
  if (mencionaTexto && (comando.includes("disminuir") || comando.includes("achicar") || comando.includes("pequena") || comando.includes("pequeno") || comando.includes("chica") || comando.includes("bajar") || comando.includes("menos") || comando.includes("reducir"))) {
    disminuirTamanoTexto();
    return;
  }
  if (mencionaTexto && comando.includes("normal")) {
    restablecerTamanoTexto();
    return;
  }
  if (comando === "agrandar" || comando === "mas grande" || comando === "hacer grande") {
    aumentarTamanoTexto();
    return;
  }
  if (comando === "achicar" || comando === "mas pequena" || comando === "mas pequeno") {
    disminuirTamanoTexto();
    return;
  }

  if (comando.includes("subir volumen") || comando.includes("sube el volumen") || comando.includes("mas volumen") || comando.includes("subir el volumen")) {
    subirVolumen();
    return;
  }
  if (comando.includes("bajar volumen") || comando.includes("baja el volumen") || comando.includes("menos volumen") || comando.includes("bajar el volumen")) {
    bajarVolumen();
    return;
  }

  if (comando.includes("rapida") || comando.includes("rapido") || comando.includes("mas rapido")) {
    establecerVelocidad("rapida");
    return;
  }
  if (comando.includes("lenta") || comando.includes("lento") || comando.includes("despacio")) {
    establecerVelocidad("lenta");
    return;
  }
  if (comando.includes("velocidad normal") || comando === "normal") {
    establecerVelocidad("normal");
    return;
  }

  if (comando.includes("describir pantalla") || comando.includes("leer pantalla") || comando.includes("que hay en pantalla")) {
    describirPantalla();
    return;
  }

  if (comando.includes("repetir")) {
    hablar(ConfigAudio.ultimoTextoLeido, false);
    return;
  }

  if (comando.includes("ayuda")) {
    hablar("Puedes decir: describir pantalla, repetir, subir volumen, bajar volumen, letra grande, letra pequeña, voz rápida, lenta o normal, niño, administrador o inicio. En el ingreso de estudiante también puedes decir: mi nombre es y tu nombre.");
    return;
  }

  if (comando.includes("inicio") || comando.includes("volver al inicio")) {
    navegarA("/", "Volviendo al inicio.");
    return;
  }
  if (comando.includes("administrador") || comando.includes("admin") || comando.includes("profesor")) {
    navegarA("/login-admin", "Entrando como administrador.");
    return;
  }
  if (comando.includes("nino") || comando.includes("nina") || comando.includes("estudiante")) {
    navegarA("/login-estudiante", "Entrando como estudiante.");
    return;
  }

  // Dictado de nombre en login de estudiante.
  const campoNombre = obtenerCampoNombre();
  if (campoNombre) {
    const esComandoNombre =
      comando.startsWith("mi nombre es ") ||
      comando.startsWith("me llamo ") ||
      comando.startsWith("soy ") ||
      comando.startsWith("nombre ");

    if (esComandoNombre) {
      escribirNombreDictado(textoOriginal);
      return;
    }

    if (comando === "ingresar" || comando === "entrar" || comando === "acceder") {
      const formulario = campoNombre.closest("form");
      if (formulario) {
        if (!campoNombre.value.trim()) {
          hablar("Primero dime tu nombre. Por ejemplo: mi nombre es Sofía Gómez.");
          return;
        }
        hablar("Ingresando con el nombre escrito.");
        setTimeout(() => formulario.submit(), 900);
        return;
      }
    }

    // Si no fue un comando conocido y estamos en login de estudiante,
    // interpretamos el texto como nombre para facilitar el uso a niños.
    if (comando.length >= 3) {
      escribirNombreDictado(textoOriginal);
      return;
    }
  }

  hablar(`No reconocí el comando ${textoOriginal}. Di ayuda para escuchar las opciones.`);
}

document.addEventListener("DOMContentLoaded", () => {
  const btnVoz = document.getElementById("btn-comandos-voz");
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (!SpeechRecognition) {
    if (btnVoz) {
      btnVoz.addEventListener("click", () => {
        hablar("Tu navegador no soporta comandos de voz. Puedes usar el ratón o el teclado.");
      });
    }
    return;
  }

  const reconocimiento = new SpeechRecognition();
  reconocimiento.lang = "es-CO";
  reconocimiento.continuous = false;
  reconocimiento.interimResults = false;

  let escuchando = false;

  function alternarMicrofono() {
    if (window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }

    if (escuchando) {
      reconocimiento.stop();
      return;
    }

    try {
      reconocimiento.start();
    } catch (_error) {
      // El navegador puede lanzar error si ya estaba iniciando.
    }
  }

  if (btnVoz) {
    btnVoz.addEventListener("click", alternarMicrofono);
  }

  document.addEventListener("keydown", (evento) => {
    if (evento.code !== "Space" || esCampoDeTexto(document.activeElement)) {
      return;
    }
    evento.preventDefault();
    alternarMicrofono();
  });

  reconocimiento.onstart = () => {
    escuchando = true;
    emitirTonoEscucha();
    if (btnVoz) {
      btnVoz.setAttribute("aria-pressed", "true");
      btnVoz.style.backgroundColor = "#F8C300";
      btnVoz.style.color = "#081C38";
    }
  };

  reconocimiento.onend = () => {
    escuchando = false;
    if (btnVoz) {
      btnVoz.setAttribute("aria-pressed", "false");
      btnVoz.style.backgroundColor = "";
      btnVoz.style.color = "";
    }
  };

  reconocimiento.onerror = (evento) => {
    escuchando = false;
    if (evento.error === "not-allowed") {
      hablar("No tengo permiso para usar el micrófono. Puedes navegar con el ratón o el teclado.");
      return;
    }
    if (evento.error === "no-speech") {
      hablar("No escuché nada. Presiona la barra espaciadora cuando quieras hablar.");
      return;
    }
    hablar("No te escuché bien. Presiona la barra espaciadora e inténtalo de nuevo.");
  };

  reconocimiento.onresult = (evento) => {
    const textoOriginal = evento.results[0][0].transcript.trim();
    procesarComandoVoz(normalizarComando(textoOriginal), textoOriginal);
  };
});
