// Configuración global de accesibilidad (valores por defecto según el SRS)
const ConfigAudio = {
    volumen: 0.5,      // 50% (rango 0.0 a 1.0)
    velocidad: 1.0,    // 1x (rango 0.5x a 2.0x)
    tamanoTexto: 0,    // 0: normal, 1: grande, 2: extra
    ultimoTextoLeido: "Bienvenido a Aprende jugando. Presiona la barra espaciadora para hablar, o elige Niño o Administrador."
};

const clasesTexto = ['texto-normal', 'texto-grande', 'texto-extra'];
const nombresTamano = ['normal', 'grande', 'extra grande'];

// Función principal para hablar en voz alta (RF02)
function hablar(texto, guardarComoUltimo = true, callbackAlTerminar = null) {
    if (!('speechSynthesis' in window)) {
        console.warn("Este navegador no soporta síntesis de voz.");
        if (callbackAlTerminar) callbackAlTerminar();
        return;
    }

    // Detener cualquier audio anterior para que no se superpongan (RF02 / RF04)
    window.speechSynthesis.cancel();

    if (!texto || texto.trim() === "") {
        if (callbackAlTerminar) callbackAlTerminar();
        return;
    }

    if (guardarComoUltimo) {
        ConfigAudio.ultimoTextoLeido = texto;
    }

    // Actualizar región aria-live para lectores de pantalla (RF01)
    const anunciador = document.getElementById('anunciador-aria');
    if (anunciador) {
        anunciador.textContent = texto;
    }

    const mensaje = new SpeechSynthesisUtterance(texto);
    mensaje.lang = 'es-ES';
    mensaje.volume = ConfigAudio.volumen;
    mensaje.rate = ConfigAudio.velocidad;

    if (callbackAlTerminar) {
        mensaje.onend = callbackAlTerminar;
        mensaje.onerror = callbackAlTerminar;
    }

    window.speechSynthesis.speak(mensaje);
}

// --- FUNCIONES DE CONTROL DE VOLUMEN Y VELOCIDAD (RF03) ---

function subirVolumen() {
    if (ConfigAudio.volumen >= 1.0) {
        hablar("El volumen ya está al máximo, 100 por ciento.");
        return;
    }
    ConfigAudio.volumen = Math.min(1.0, Math.round((ConfigAudio.volumen + 0.25) * 100) / 100);
    actualizarTextoBotonVolumen();
    hablar(`Volumen subido al ${Math.round(ConfigAudio.volumen * 100)} por ciento.`);
}

function bajarVolumen() {
    if (ConfigAudio.volumen <= 0.25) {
        hablar("El volumen ya está en el mínimo audible, 25 por ciento.");
        return;
    }
    ConfigAudio.volumen = Math.max(0.25, Math.round((ConfigAudio.volumen - 0.25) * 100) / 100);
    actualizarTextoBotonVolumen();
    hablar(`Volumen bajado al ${Math.round(ConfigAudio.volumen * 100)} por ciento.`);
}

function actualizarTextoBotonVolumen() {
    const btnVolumen = document.getElementById('btn-volumen');
    if (btnVolumen) {
        const porcentaje = Math.round(ConfigAudio.volumen * 100);
        btnVolumen.setAttribute('data-descripcion', `Control de volumen. Volumen actual al ${porcentaje} por ciento.`);
    }
}

function establecerVelocidad(modo) {
    const btnVelocidad = document.getElementById('btn-velocidad');
    let etiqueta = "normal";

    if (modo === 'rapida') {
        ConfigAudio.velocidad = 1.5;
        etiqueta = "rápida";
    } else if (modo === 'lenta') {
        ConfigAudio.velocidad = 0.7;
        etiqueta = "lenta";
    } else {
        ConfigAudio.velocidad = 1.0;
        etiqueta = "normal";
    }

    if (btnVelocidad) {
        btnVelocidad.setAttribute('data-descripcion', `Control de velocidad de voz. Velocidad actual ${etiqueta}.`);
    }
    hablar(`Audiodescripción ${etiqueta} activada.`);
}

// --- FUNCIONES DE TAMAÑO DE TEXTO (RF01 / RNF12) ---

function aplicarClaseTamano() {
    document.body.classList.remove(...clasesTexto);
    document.body.classList.add(clasesTexto[ConfigAudio.tamanoTexto]);

    const btnTamano = document.getElementById('btn-tamano-texto');
    const nombre = nombresTamano[ConfigAudio.tamanoTexto];
    if (btnTamano) {
        btnTamano.setAttribute('data-descripcion', `Cambiar tamaño del texto. Tamaño actual ${nombre}.`);
    }
    return nombre;
}

function aumentarTamanoTexto() {
    if (ConfigAudio.tamanoTexto >= clasesTexto.length - 1) {
        hablar("La letra ya está en el tamaño más grande.");
        return;
    }
    ConfigAudio.tamanoTexto++;
    const nombre = aplicarClaseTamano();
    hablar(`Letra aumentada a tamaño ${nombre}.`);
}

function disminuirTamanoTexto() {
    if (ConfigAudio.tamanoTexto <= 0) {
        hablar("La letra ya está en el tamaño normal.");
        return;
    }
    ConfigAudio.tamanoTexto--;
    const nombre = aplicarClaseTamano();
    hablar(`Letra reducida a tamaño ${nombre}.`);
}

function restablecerTamanoTexto() {
    ConfigAudio.tamanoTexto = 0;
    const nombre = aplicarClaseTamano();
    hablar(`Letra en tamaño ${nombre}.`);
}

// --- EVENTOS DEL DOM ---

document.addEventListener('DOMContentLoaded', () => {
    // 1. Lectura al pasar el mouse o enfocar con teclado (RF01 / RF04)
    const elementosDescriptivos = document.querySelectorAll('[data-descripcion]');
    elementosDescriptivos.forEach(elemento => {
        elemento.addEventListener('mouseenter', () => {
            const desc = elemento.getAttribute('data-descripcion');
            hablar(desc);
        });

        elemento.addEventListener('focus', () => {
            const desc = elemento.getAttribute('data-descripcion');
            hablar(desc);
        });
    });

    // 2. Botón Volumen (clic cíclico)
    const btnVolumen = document.getElementById('btn-volumen');
    if (btnVolumen) {
        btnVolumen.addEventListener('click', () => {
            if (ConfigAudio.volumen >= 1.0) {
                ConfigAudio.volumen = 0.25;
            } else {
                ConfigAudio.volumen = Math.round((ConfigAudio.volumen + 0.25) * 100) / 100;
            }
            actualizarTextoBotonVolumen();
            hablar(`Volumen al ${Math.round(ConfigAudio.volumen * 100)} por ciento.`);
        });
    }

    // 3. Botón Velocidad de voz (clic cíclico: Normal -> Rápida -> Lenta)
    const btnVelocidad = document.getElementById('btn-velocidad');
    if (btnVelocidad) {
        const modos = ['normal', 'rapida', 'lenta'];
        let indiceModo = 0;

        btnVelocidad.addEventListener('click', () => {
            indiceModo = (indiceModo + 1) % modos.length;
            establecerVelocidad(modos[indiceModo]);
        });
    }

    // 4. Botón Tamaño del texto (clic cíclico: Normal -> Grande -> Extra grande)
    const btnTamano = document.getElementById('btn-tamano-texto');
    if (btnTamano) {
        btnTamano.addEventListener('click', () => {
            ConfigAudio.tamanoTexto = (ConfigAudio.tamanoTexto + 1) % clasesTexto.length;
            const nombre = aplicarClaseTamano();
            hablar(`Tamaño de texto ${nombre}.`);
        });
    }
});