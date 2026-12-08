document.addEventListener('DOMContentLoaded', () => {
    let audioHabilitado = false;

    const habilitarAudioInicial = (evento) => {
        if (!audioHabilitado) {
            audioHabilitado = true;
            // Si el usuario presionó la barra espaciadora, dejamos que hable el micrófono primero
            if (evento.type === 'keydown' && evento.code === 'Space') {
                return;
            }
            hablar("Bienvenido a Aprende jugando. Presiona la barra espaciadora para hablar, o elige Niño o Administrador.");
            document.removeEventListener('click', habilitarAudioInicial);
            document.removeEventListener('keydown', habilitarAudioInicial);
        }
    };

    document.addEventListener('click', habilitarAudioInicial);
    document.addEventListener('keydown', habilitarAudioInicial);
});