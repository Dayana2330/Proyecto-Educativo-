// Genera un tono suave para indicar al niño que el micrófono está escuchando (RNF04)
function emitirTonoEscucha() {
    try {
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        const oscilador = audioCtx.createOscillator();
        const ganancia = audioCtx.createGain();

        oscilador.type = 'sine';
        oscilador.frequency.setValueAtTime(520, audioCtx.currentTime);
        ganancia.gain.setValueAtTime(0.15, audioCtx.currentTime);
        ganancia.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 0.25);

        oscilador.connect(ganancia);
        ganancia.connect(audioCtx.destination);

        oscilador.start();
        oscilador.stop(audioCtx.currentTime + 0.25);
    } catch (e) {
        // Si el navegador bloquea AudioContext, continúa silenciosamente
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const btnVoz = document.getElementById('btn-comandos-voz');
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
        if (btnVoz) {
            btnVoz.addEventListener('click', () => {
                hablar("Tu navegador no soporta comandos de voz. Puedes usar el ratón o el teclado.");
            });
        }
        return;
    }

    const reconocimiento = new SpeechRecognition();
    reconocimiento.lang = 'es-CO';
    reconocimiento.continuous = false;
    reconocimiento.interimResults = false;

    let escuchando = false;

    function activarMicrofono() {
        if ('speechSynthesis' in window) {
            window.speechSynthesis.cancel();
        }

        if (escuchando) {
            reconocimiento.stop();
        } else {
            try {
                reconocimiento.start();
            } catch (e) {
                console.error("Error al iniciar reconocimiento:", e);
            }
        }
    }

    if (btnVoz) {
        btnVoz.addEventListener('click', activarMicrofono);
    }

    document.addEventListener('keydown', (evento) => {
        if (evento.code === 'Space') {
            const activo = document.activeElement;
            const esCampoTexto = activo && (activo.tagName === 'INPUT' || activo.tagName === 'TEXTAREA');

            if (!esCampoTexto) {
                evento.preventDefault();
                activarMicrofono();
            }
        }
    });

    reconocimiento.onstart = () => {
        escuchando = true;
        emitirTonoEscucha();
        if (btnVoz) {
            btnVoz.setAttribute('aria-pressed', 'true');
            btnVoz.style.backgroundColor = '#F8C300';
            btnVoz.style.color = '#081C38';
        }
    };

    reconocimiento.onend = () => {
        escuchando = false;
        if (btnVoz) {
            btnVoz.setAttribute('aria-pressed', 'false');
            btnVoz.style.backgroundColor = '';
            btnVoz.style.color = '';
        }
    };

    reconocimiento.onerror = (evento) => {
        escuchando = false;
        if (evento.error === 'not-allowed') {
            hablar("No tengo permiso para usar el micrófono. Puedes navegar con el ratón o el teclado.");
        } else if (evento.error === 'no-speech') {
            hablar("No escuché nada. Presiona la barra espaciadora cuando quieras hablar.");
        } else {
            hablar("No te escuché bien. Presiona la barra espaciadora e inténtalo de nuevo.");
        }
    };

    reconocimiento.onresult = (evento) => {
        const rawComando = evento.results[0][0].transcript.toLowerCase().trim();
        const comando = rawComando.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
        procesarComandoVoz(comando, rawComando);
    };
});

function procesarComandoVoz(comando, textoOriginal) {
    // --- 1. COMANDOS DE TAMAÑO DE LETRA / TEXTO (pensados para niños) ---
    const mencionaTexto = comando.includes('letra') || comando.includes('letras') || comando.includes('texto') || comando.includes('palabras');

    if (mencionaTexto && (comando.includes('aumentar') || comando.includes('agrandar') || comando.includes('grande') || comando.includes('subir') || comando.includes('mas'))) {
        aumentarTamanoTexto();
    } 
    else if (mencionaTexto && (comando.includes('disminuir') || comando.includes('achicar') || comando.includes('pequena') || comando.includes('pequeno') || comando.includes('chica') || comando.includes('bajar') || comando.includes('menos') || comando.includes('reducir'))) {
        disminuirTamanoTexto();
    } 
    else if (mencionaTexto && comando.includes('normal')) {
        restablecerTamanoTexto();
    }
    // Frases cortas directas sin decir "letra"
    else if (comando === 'agrandar' || comando === 'mas grande' || comando === 'hacer grande') {
        aumentarTamanoTexto();
    }
    else if (comando === 'achicar' || comando === 'mas pequena' || comando === 'mas pequeno') {
        disminuirTamanoTexto();
    }

    // --- 2. COMANDOS DE VOLUMEN (RF03) ---
    else if (comando.includes('subir volumen') || comando.includes('sube el volumen') || comando.includes('mas volumen') || comando.includes('subir el volumen')) {
        subirVolumen();
    } 
    else if (comando.includes('bajar volumen') || comando.includes('baja el volumen') || comando.includes('menos volumen') || comando.includes('bajar el volumen')) {
        bajarVolumen();
    } 

    // --- 3. COMANDOS DE VELOCIDAD DE AUDIODESCRIPCIÓN (RF03) ---
    else if (comando.includes('rapida') || comando.includes('rapido') || comando.includes('mas rapido')) {
        establecerVelocidad('rapida');
    } 
    else if (comando.includes('lenta') || comando.includes('lento') || comando.includes('despacio')) {
        establecerVelocidad('lenta');
    } 
    else if (comando.includes('normal')) {
        establecerVelocidad('normal');
    } 

    // --- 4. COMANDOS DE NAVEGACIÓN (RF04) ---
    else if (comando.includes('nino') || comando.includes('nina') || comando.includes('estudiante')) {
        hablar("Entrando como estudiante.");
        setTimeout(() => { window.location.href = '/login-estudiante'; }, 1300);
    } 
    else if (comando.includes('administrador') || comando.includes('admin') || comando.includes('profesor')) {
        hablar("Entrando como administrador.");
        setTimeout(() => { window.location.href = '/login-admin'; }, 1300);
    } 
    else if (comando.includes('repetir')) {
        hablar(ConfigAudio.ultimoTextoLeido, false);
    } 
    else if (comando.includes('ayuda')) {
        hablar("Estás en la pantalla principal. Presiona la barra espaciadora y di: niño, administrador, subir volumen, bajar volumen, letra grande, letra pequeña, o audiodescripción rápida, lenta o normal.");
    } 
    else if (comando.includes('inicio')) {
        hablar("Ya estás en la pantalla de inicio.");
    } 
    else {
        hablar(`No reconocí el comando ${textoOriginal}. Puedes decir: niño, administrador, letra grande, letra pequeña, subir volumen o bajar volumen.`);
    }
}