/**
 * Comandos de voz (RF04).
 * Activa el micrófono con el botón o la tecla Control y ejecuta comandos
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

function emitirTonoResultado(correcto) {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;

    if (navigator.vibrate) {
      navigator.vibrate(correcto ? [35, 40, 35] : [90]);
    }

    const volumenBase = typeof ConfigAudio === "undefined" ? 0.5 : Number(ConfigAudio.volumen);
    const volumen = Number.isFinite(volumenBase) ? Math.max(0, Math.min(1, volumenBase)) : 0.5;
    if (volumen === 0) return;

    const audioCtx = new AudioCtx();
    const ahora = audioCtx.currentTime;
    const notas = correcto ? [523.25, 659.25] : [329.63, 261.63];
    const gananciaMaxima = Math.min(0.25, (correcto ? 0.22 : 0.18) * volumen);

    notas.forEach((frecuencia, indice) => {
      const inicio = ahora + indice * 0.16;
      const oscilador = audioCtx.createOscillator();
      const ganancia = audioCtx.createGain();
      oscilador.type = "triangle";
      oscilador.frequency.setValueAtTime(frecuencia, inicio);
      ganancia.gain.setValueAtTime(0.0001, inicio);
      ganancia.gain.exponentialRampToValueAtTime(gananciaMaxima, inicio + 0.03);
      ganancia.gain.exponentialRampToValueAtTime(0.0001, inicio + 0.24);
      oscilador.connect(ganancia);
      ganancia.connect(audioCtx.destination);
      oscilador.start(inicio);
      oscilador.stop(inicio + 0.25);
    });

    window.setTimeout(() => {
      if (typeof audioCtx.close === "function") {
        const cierre = audioCtx.close();
        if (cierre && typeof cierre.catch === "function") cierre.catch(() => {});
      }
    }, 700);
  } catch (_error) {
    // Si el navegador bloquea AudioContext, continúa con texto y voz.
  }
}

function hablarEnActividad(texto) {
  if (typeof window.hablarActividad === "function") {
    window.hablarActividad(texto);
    return;
  }
  hablar(texto);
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
  hablar(`Nombre escrito: ${nombre}. Si esta bien, activa el microfono con Control y di ingresar, o presiona el boton Ingresar.`);
  return true;
}

const NUMEROS_NIVEL = {
  uno: 1, una: 1, primer: 1, primero: 1,
  dos: 2, segundo: 2,
  tres: 3, tercero: 3,
  cuatro: 4, cuarto: 4,
  cinco: 5, quinto: 5,
  seis: 6,
  siete: 7, septimo: 7,
  ocho: 8, octavo: 8,
  nueve: 9, noveno: 9,
  diez: 10, decimo: 10,
};

function numeroNivelDesdeComando(comando) {
  const expresion = "(?:(?:nivel|niveles)\\s+)|(?:\\s+(?:nivel|niveles)$)";
  const coincidencia = comando.match(new RegExp(`(?:${expresion})(\\d+|[a-z]+)`, "i"));
  if (coincidencia) {
    const valor = coincidencia[1];
    return /^\d+$/.test(valor) ? Number(valor) : (NUMEROS_NIVEL[valor] ?? null);
  }

  const ordinal = comando.match(/^(primer|primero|segundo|tercero|cuarto|quinto|sexto|septimo|octavo|noveno|decimo)\s+nivel\b/);
  if (ordinal) return NUMEROS_NIVEL[ordinal[1]] ?? null;

  return null;
}

function seleccionarNivelPorVoz(comando) {
  const tarjetas = Array.from(document.querySelectorAll(".tarjeta-nivel"));
  if (!tarjetas.length) return false;

  const numero = numeroNivelDesdeComando(comando);
  let destino = numero === null
    ? null
    : tarjetas.find((tarjeta) => Number(tarjeta.dataset.nivel) === numero);

  if (!destino) {
    destino = tarjetas.find((tarjeta) => {
      const titulo = normalizarComando(tarjeta.dataset.titulo || "");
      return titulo && (comando.includes(titulo) || titulo.includes(comando));
    });
  }

  if (!destino && (numero !== null || comando.startsWith("nivel"))) {
    hablar("No encontre ese nivel. Puedes decir, por ejemplo, nivel 1.");
    return true;
  }
  if (!destino) return false;

  if (destino.getAttribute("aria-disabled") === "true") {
    hablar("Ese nivel esta bloqueado. Aprueba el nivel anterior para abrirlo.");
    return true;
  }

  navegarA(destino.href, `Abriendo nivel ${destino.dataset.nivel}.`);
  return true;
}

function responderOpcionPorVoz(comando) {
  const botones = Array.from(document.querySelectorAll(".btn-opcion:not([disabled])"));
  if (!botones.length) return false;

  // Evita que comandos reservados se confundan con opciones cortas (por ejemplo, "ayuda" con "A").
  if (comando.includes("ayuda") || comando.includes("repetir")) return false;

  const texto = comando
    .replace(/^(responder|seleccionar|elige|eligir|escoger|marcar)\s+/, "")
    .replace(/^(la\s+)?opcion\s+/, "")
    .trim();

  if (!texto || texto === "opciones") return false;

  const destino = botones.find((boton) => {
    const valor = normalizarComando(boton.dataset.opcion || boton.textContent || "");
    return valor === texto || valor.includes(texto) || texto.includes(valor);
  });

  if (!destino) {
    hablar(`No encontre la opcion ${texto}. Di el nombre de una de las opciones.`);
    return true;
  }

  destino.click();
  return true;
}

function volverPorVoz() {
  const enlace = Array.from(document.querySelectorAll("a.btn-accion, a.btn-panel"))
    .find((a) => normalizarComando(a.textContent || "").startsWith("volver"));
  if (!enlace) return false;
  hablar("Volviendo.");
  setTimeout(() => { window.location.href = enlace.href; }, 700);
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

  // Pantalla de niveles: elegir nivel por número, nombre o título.
  if (seleccionarNivelPorVoz(comando)) return;

  // Confirmación antes de enviar el resultado: "sí" envía, "no" permite revisar.
  const confirmacion = document.getElementById("confirmacion-resultado");
  if (confirmacion && !confirmacion.hidden && !comando.includes("ayuda")) {
    const quiereEnviar =
      comando === "si" || comando === "aceptar" || comando === "confirmar" ||
      comando === "enviar" || comando.includes("enviar resultado") ||
      comando === "continuar" || comando === "siguiente" || comando.includes("continuar");
    if (quiereEnviar) {
      const botonConfirmar = document.getElementById("btn-confirmar");
      if (botonConfirmar) botonConfirmar.click();
      return;
    }

    const quiereRevisar = comando === "no" || comando.includes("revisar");
    if (quiereRevisar) {
      const botonRevisar = document.getElementById("btn-revisar");
      if (botonRevisar) botonRevisar.click();
      return;
    }

    hablarEnActividad("Di si para continuar o enviar, o no para revisar las preguntas.");
    return;
  }

  // Pantalla de actividad: escuchar, pistas, progreso, responder y avanzar.
  if (document.getElementById("contenedor-opciones")) {
    if (comando.includes("pista") || comando === "ayudame" || comando.includes("ayudame")) {
      const botonPista = document.getElementById("btn-pista");
      if (botonPista && !botonPista.hidden && !botonPista.disabled) {
        botonPista.click();
      } else if (botonPista && !botonPista.hidden) {
        hablarEnActividad("Ya escuchaste las tres pistas de esta pregunta. Puedes intentar responder.");
      } else {
        hablarEnActividad("Esta pregunta no tiene pista. Puedes decir escuchar pregunta.");
      }
      return;
    }

    if (comando.includes("sin prisa") || comando.includes("sin tiempo") || comando === "tiempo" || comando.includes("no hay tiempo")) {
      hablarEnActividad("Sigue a tu ritmo.");
      return;
    }

    if (comando.includes("progreso") || comando.includes("que pregunta")) {
      const textoProgreso = document.getElementById("progreso-texto");
      hablarEnActividad(textoProgreso ? textoProgreso.textContent : "Progreso de la actividad");
      return;
    }

    if (comando.includes("escuchar pregunta") || comando.includes("leer pregunta") || comando === "escuchar") {
      const botonEscuchar = document.getElementById("btn-escuchar");
      if (botonEscuchar) botonEscuchar.click();
      return;
    }

    if (comando === "siguiente" || comando === "continuar" || comando.includes("continuar") || comando.includes("siguiente pregunta") || comando.includes("ver resultado") || comando === "resultado") {
      const botonSiguiente = document.getElementById("btn-siguiente");
      if (botonSiguiente && !botonSiguiente.hidden) {
        botonSiguiente.click();
      } else {
        hablarEnActividad("Primero elige una opcion para continuar.");
      }
      return;
    }

    if (responderOpcionPorVoz(comando)) return;
    if (comando === "volver" && volverPorVoz()) return;
  }

  // Pantalla de resultado: continuar al siguiente paso, reintentar o volver.
  if (document.querySelector(".tarjeta-resultado")) {
    const pideReintentar = comando.includes("reintentar") ||
      comando.includes("intentar otra vez") ||
      comando.includes("intentarlo otra vez") ||
      comando.includes("otra vez") ||
      comando.includes("repetir actividad");
    if (pideReintentar) {
      const enlace = Array.from(document.querySelectorAll("a.btn-panel, a.btn-continuar, a.btn-accion"))
        .find((a) => /reintentar|intentar otra vez/i.test((a.textContent || "").trim()));
      if (enlace) {
        hablar("Intentando otra vez.");
        setTimeout(() => { window.location.href = enlace.href; }, 700);
        return;
      }
    }
    const pideContinuar = comando === "continuar" ||
      comando === "siguiente" ||
      comando.includes("continuar") ||
      comando.includes("siguiente nivel") ||
      comando.includes("ir al siguiente nivel");
    if (pideContinuar) {
      const enlace = document.querySelector("a.btn-continuar, a.btn-panel-principal");
      if (enlace) {
        hablar("Continuando.");
        setTimeout(() => { window.location.href = enlace.href; }, 700);
        return;
      }
    }
    if (comando === "volver" && volverPorVoz()) return;
  }

  if (comando.includes("ver niveles") || comando === "niveles") {
    const enlace = Array.from(document.querySelectorAll("a.btn-panel, a.btn-niveles"))
      .find((a) => /ver niveles/i.test((a.textContent || "").trim()));
    if (enlace) {
      hablar("Abriendo los niveles.");
      setTimeout(() => { window.location.href = enlace.href; }, 700);
      return;
    }
  }

  if (comando.includes("repetir")) {
    hablar(ConfigAudio.ultimoTextoLeido, false, null, {
      velocidad: EstadoAudio.ultimaVelocidad || ConfigAudio.velocidad,
      bloquearNavegacion: Boolean(EstadoAudio.ultimoBloquearNavegacion),
    });
    return;
  }

  if (comando.includes("ayuda")) {
    if (obtenerCampoNombre()) {
      hablar("Puedes decir: mi nombre es y tu nombre, o decir tu codigo de cuatro numeros, por ejemplo codigo 1 2 3 4. Para enviar, activa el microfono con Control y di ingresar. Tambien puedes decir describir pantalla, repetir, subir o bajar volumen o velocidad, letra grande o pequena, o inicio.");
    } else if (document.getElementById("video-leccion") || document.getElementById("btn-continuar")) {
      hablar("Puedes decir: reproducir video, pausar, repetir video, o continuar para avanzar al siguiente paso. Tambien puedes decir describir pantalla, volver a modulos, o cerrar sesion.");
    } else if (document.querySelector(".tarjeta-nivel")) {
      hablar("Puedes decir nivel 1, nivel uno, o el nombre del nivel para abrir directamente el primer paso de su ruta. Tambien puedes decir describir pantalla, volver a mis modulos, o cerrar sesion.");
    } else if (document.getElementById("contenedor-opciones")) {
      hablarEnActividad("Puedes decir escuchar pregunta, escuchar pista, otra pista, ayudame, el nombre de una opcion, siguiente o progreso. Para continuar di siguiente; luego di si para continuar o enviar, o no, revisar. Tambien puedes decir volver y describir pantalla.");
    } else if (document.querySelector(".tarjeta-resultado")) {
      hablar("Puedes decir continuar, reintentar actividad, reintentar actividad final, ir al siguiente nivel, ver niveles, o volver a mis modulos. Tambien puedes decir describir pantalla.");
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

  // Leccion del modulo: continuar al siguiente paso exacto de la ruta.
  const botonContinuar = document.getElementById("btn-continuar") || document.querySelector("a.btn-continuar");
  const pideContinuarEnRuta = comando === "continuar" ||
    comando === "siguiente" ||
    comando.includes("continuar") ||
    comando.includes("empezar actividades") ||
    comando.includes("iniciar actividades") ||
    comando.includes("comenzar actividades") ||
    comando.includes("seguir a las actividades") ||
    comando.includes("ir a las actividades") ||
    comando.includes("ir a actividades") ||
    comando.includes("siguiente paso") ||
    comando === "empezar" ||
    comando === "iniciar" ||
    comando === "comenzar";
  if (botonContinuar && pideContinuarEnRuta) {
    hablar("Continuando con el siguiente paso.");
    setTimeout(() => { window.location.href = botonContinuar.href; }, 700);
    return;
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
        hablar(`Codigo escrito: ${codigo.split("").join(" ")}. Si esta bien, activa el microfono con Control y di ingresar, o presiona el boton Ingresar.`);
        return;
      }
      hablar("No entendi el codigo. Dilo con cuatro numeros, por ejemplo: codigo 1 2 3 4. Activa el microfono con Control cuando quieras.");
      return;
    }

    // Si el usuario dicto solo numeros (ej. "1234"), lo tratamos como codigo.
    const soloDigitos = (textoOriginal || "").replace(/\D/g, "");
    const textoSoloDigitos = (comando || "").replace(/\s+/g, "");
    if (/^\d+$/.test(textoSoloDigitos) && soloDigitos.length > 0) {
      if (soloDigitos.length === 4) {
        campoNombre.value = soloDigitos;
        campoNombre.focus();
        hablar(`Codigo escrito: ${soloDigitos.split("").join(" ")}. Si esta bien, activa el microfono con Control y di ingresar, o presiona el boton Ingresar.`);
        return;
      }
      hablar("El codigo debe tener cuatro numeros. Activa el microfono con Control e intenta de nuevo.");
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
          hablar("Primero dime tu nombre o tu codigo de cuatro numeros. Por ejemplo: mi nombre es Sofia Gomez, o codigo 1 2 3 4. Luego activa el microfono con Control y di ingresar.");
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

  // El micrófono se activa al presionar y soltar solo la tecla Control.
  // Si Control se usa como modificador (Ctrl+C, Ctrl+V, ...), no se activa.
  let teclaConControl = false;

  document.addEventListener("keydown", (evento) => {
    if (evento.key === "Control") {
      if (!evento.repeat) teclaConControl = false;
      return;
    }
    if (evento.ctrlKey) teclaConControl = true;
  });

  document.addEventListener("keyup", (evento) => {
    if (evento.key !== "Control") return;
    const activar = !teclaConControl;
    teclaConControl = false;
    if (activar) alternarMicrofono();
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
      hablar("No escuché nada. Presiona Control cuando quieras hablar.");
      return;
    }
    hablar("No te escuché bien. Presiona Control e inténtalo de nuevo.");
  };

  reconocimiento.onresult = (evento) => {
    const textoOriginal = evento.results[0][0].transcript.trim();
    procesarComandoVoz(normalizarComando(textoOriginal), textoOriginal);
  };
});
