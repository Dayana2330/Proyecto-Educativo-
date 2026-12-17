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
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[.,;:!?¿¡]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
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
  hablar(`Nombre escrito: ${nombre}. Si esta bien, activa el microfono con Control mas espacio y di ingresar, o presiona el boton Ingresar.`);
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

  if (comando.includes("subir velocidad") || comando.includes("aumentar velocidad") || comando.includes("mas velocidad") || comando.includes("velocidad rapida") || comando.includes("voz rapida")) {
    subirVelocidad();
    return;
  }
  if (comando.includes("bajar velocidad") || comando.includes("disminuir velocidad") || comando.includes("menos velocidad") || comando.includes("velocidad lenta") || comando.includes("voz lenta") || comando.includes("mas lento") || comando.includes("mas despacio")) {
    bajarVelocidad();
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
  if (comando.includes("velocidad normal") || comando === "normal" || comando.includes("voz normal")) {
    establecerVelocidad("normal");
    return;
  }

  if (comando.includes("describir pantalla") || comando.includes("leer pantalla") || comando.includes("que hay en pantalla")) {
    const videoLeccion = document.getElementById("video-leccion");
    if (videoLeccion && !videoLeccion.paused) {
      videoLeccion.pause();
    }
    describirPantalla();
    return;
  }

  // Controles de video por voz (pantalla de video del modulo).
  const videoLeccion = document.getElementById("video-leccion");
  if (videoLeccion) {
    if (comando.includes("repetir video") || comando.includes("repetir el video") || comando.includes("reiniciar video")) {
      if (typeof detenerVozActual === "function") detenerVozActual();
      videoLeccion.currentTime = 0;
      videoLeccion.play().catch(() => {});
      return;
    }
    if (comando.includes("pausar") || comando.includes("pausa") || comando.includes("detener video")) {
      videoLeccion.pause();
      hablar("Video en pausa.");
      return;
    }
    if (comando.includes("reproducir") || comando.includes("poner video") || comando.includes("play") || comando.includes("continuar video")) {
      if (typeof detenerVozActual === "function") detenerVozActual();
      videoLeccion.play().catch(() => {});
      return;
    }
  }

  if (comando.includes("repetir")) {
    hablar(ConfigAudio.ultimoTextoLeido, false);
    return;
  }

  if (comando.includes("ayuda")) {
    if (obtenerCampoNombre()) {
      hablar("Puedes decir: mi nombre es y tu nombre, o decir tu codigo de cuatro numeros, por ejemplo codigo 1 2 3 4. Para enviar, activa el microfono con Control mas espacio y di ingresar. Tambien puedes decir describir pantalla, repetir, subir o bajar volumen o velocidad, letra grande o pequena, o inicio.");
    } else if (document.getElementById("video-leccion")) {
      hablar("Puedes decir: reproducir video, pausar, repetir video, o empezar actividades. Tambien puedes decir describir pantalla, volver a modulos, o cerrar sesion.");
    } else if (window.location.pathname.startsWith("/estudiante")) {
      const nombresModulos = Array.from(document.querySelectorAll(".tarjeta-rol .etiqueta-rol"))
        .map((el) => normalizarComando(el.textContent || "").trim())
        .filter(Boolean);
      const modulosTexto = nombresModulos.length ? `Puedes decir: ${nombresModulos.join(" o ")} para abrir un modulo. ` : "";
      hablar(`${modulosTexto}Tambien puedes decir: describir pantalla, repetir, subir o bajar volumen, subir o bajar velocidad, letra grande o pequena, o cerrar sesion.`);
    } else {
      hablar("Puedes decir: describir pantalla, repetir, subir volumen, bajar volumen, letra grande, letra pequena, voz rapida, lenta o normal, nino o nina.");
    }
    return;
  }

  if (comando.includes("cerrar sesion") || comando === "salir") {
    const formLogout = document.querySelector('form[action*="logout"]');
    if (formLogout) {
      hablar("Cerrando sesion.");
      setTimeout(() => formLogout.submit(), 700);
      return;
    }
  }

  if (comando.includes("modulos") || comando.includes("mis modulos") || comando.includes("volver a modulos")) {
    if (window.location.pathname.startsWith("/estudiante")) {
      navegarA("/estudiante/", "Volviendo a tus modulos.");
      return;
    }
  }

  if (comando.includes("inicio") || comando.includes("volver al inicio")) {
    if (window.location.pathname.startsWith("/estudiante")) {
      navegarA("/estudiante/", "Volviendo a tus modulos.");
    } else if (window.location.pathname === "/") {
      hablar("Ya estás en la pantalla de inicio.");
    } else {
      navegarA("/", "Volviendo al inicio.");
    }
    return;
  }
  if (comando.includes("nino") || comando.includes("nina") || comando.includes("estudiante")) {
    navegarA("/login-estudiante", "Entrando como estudiante.");
    return;
  }

  // Leccion del modulo: iniciar actividades por voz.
  if (comando.includes("empezar actividades") || comando.includes("iniciar actividades") || comando.includes("comenzar actividades") || comando.includes("seguir a las actividades") || comando.includes("ir a las actividades") || comando.includes("ir a actividades") || comando.includes("siguiente") || comando === "empezar" || comando === "iniciar" || comando === "comenzar") {
    const link = Array.from(document.querySelectorAll("a.btn-actividad")).find((a) => /empezar actividades/i.test((a.textContent || "").trim()));
    if (link) {
      hablar("Empezando actividades.");
      setTimeout(() => { window.location.href = link.href; }, 700);
      return;
    }
  }

  if (comando.includes("ver video") || comando.includes("ver leccion") || comando.includes("repetir leccion") || comando.includes("volver al video") || comando.includes("volver a la leccion")) {
    const link = Array.from(document.querySelectorAll("a.btn-actividad")).find((a) => /ver (video|leccion)/i.test((a.textContent || "").trim()));
    if (link) {
      hablar("Abriendo el video.");
      setTimeout(() => { window.location.href = link.href; }, 700);
      return;
    }
  }

  // Abrir modulo por voz (panel estudiante): "espanol", "matematicas", etc.
  const enlacesModulo = Array.from(document.querySelectorAll('a.tarjeta-rol'));
  if (enlacesModulo.length > 0) {
    const objetivo = normalizarComando(textoOriginal);
    const coincidencia = enlacesModulo.find((a) => {
      const etiqueta = a.querySelector('.etiqueta-rol');
      const nombre = normalizarComando((etiqueta ? etiqueta.textContent : a.textContent) || '');
      return nombre && (objetivo === nombre || objetivo.includes(nombre) || nombre.includes(objetivo));
    });
    if (coincidencia) {
      const etiqueta = coincidencia.querySelector('.etiqueta-rol');
      const nombre = ((etiqueta ? etiqueta.textContent : coincidencia.textContent) || '').trim();
      hablar(`Abriendo ${nombre}.`);
      setTimeout(() => { window.location.href = coincidencia.href; }, 700);
      return;
    }
  }

  // Dictado de nombre/codigo en login de estudiante.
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

    const esComandoCodigo =
      comando.startsWith("mi codigo es ") ||
      comando.startsWith("codigo es ") ||
      comando.startsWith("codigo ") ||
      comando.startsWith("el codigo es ");

    const extraerCodigo = (texto) => {
      const digitos = (texto || "").replace(/\D/g, "");
      return digitos.length === 4 ? digitos : "";
    };

    if (esComandoCodigo) {
      const codigo = extraerCodigo(textoOriginal);
      if (codigo) {
        campoNombre.value = codigo;
        campoNombre.focus();
        hablar(`Codigo escrito: ${codigo.split("").join(" ")}. Si esta bien, activa el microfono con Control mas espacio y di ingresar, o presiona el boton Ingresar.`);
        return;
      }
      hablar("No entendi el codigo. Dilo con cuatro numeros, por ejemplo: codigo 1 2 3 4. Activa el microfono con Control mas espacio cuando quieras.");
      return;
    }

    // Si el usuario dicto solo numeros (ej. "1234"), lo tratamos como codigo.
    const soloDigitos = (textoOriginal || "").replace(/\D/g, "");
    const textoSoloDigitos = (comando || "").replace(/\s+/g, "");
    if (/^\d+$/.test(textoSoloDigitos) && soloDigitos.length > 0) {
      if (soloDigitos.length === 4) {
        campoNombre.value = soloDigitos;
        campoNombre.focus();
        hablar(`Codigo escrito: ${soloDigitos.split("").join(" ")}. Si esta bien, activa el microfono con Control mas espacio y di ingresar, o presiona el boton Ingresar.`);
        return;
      }
      hablar("El codigo debe tener cuatro numeros. Activa el microfono con Control mas espacio e intenta de nuevo.");
      return;
    }

    const quiereIngresar = (
      comando === "ingresar" || comando === "entrar" || comando === "acceder" ||
      comando === "ingresa" || comando === "entra" || comando === "accede" ||
      comando === "iniciar" || comando === "iniciar sesion" ||
      comando.includes("ingresar") || comando.includes("iniciar sesion")
    );
    if (quiereIngresar) {
      const formulario = campoNombre.closest("form");
      if (formulario) {
        if (!campoNombre.value.trim()) {
          hablar("Primero dime tu nombre o tu codigo de cuatro numeros. Por ejemplo: mi nombre es Sofia Gomez, o codigo 1 2 3 4. Luego activa el microfono con Control mas espacio y di ingresar.");
          return;
        }
        hablar("Ingresando.");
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
    if (typeof detenerVozActual === "function") {
      detenerVozActual();
    } else if (window.speechSynthesis) {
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
    if (evento.code !== "Space") return;

    const activo = esCampoDeTexto(document.activeElement);
    if (activo) {
      const campoNombre = obtenerCampoNombre();
      const enCampoNombre = campoNombre && document.activeElement === campoNombre;
      // En el campo de nombre vacío, la barra espaciadora activa el micrófono para dictar.
      // Si ya hay texto, Ctrl+Espacio activa el micrófono (para poder escribir espacios a mano).
      const permitirEnNombre = enCampoNombre && (evento.ctrlKey || !campoNombre.value.trim());
      if (!permitirEnNombre) return;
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
