(function () {
    'use strict';

    var csrfMeta = document.querySelector('meta[name="csrf-token"]');
    var csrfToken = csrfMeta ? csrfMeta.getAttribute('content') : '';

    // ------------------------------------------------------------------
    // Toasts
    // ------------------------------------------------------------------
    function obtenerStackToasts() {
        var stack = document.getElementById('toast-stack');
        if (!stack) {
            stack = document.createElement('div');
            stack.id = 'toast-stack';
            stack.className = 'toast-stack';
            stack.setAttribute('aria-live', 'polite');
            document.body.appendChild(stack);
        }
        return stack;
    }

    function programarCierreToast(toast) {
        var esError = toast && toast.classList && toast.classList.contains('toast-error');
        window.setTimeout(function () {
            if (!toast || !toast.parentNode) return;
            toast.classList.add('saliendo');
            window.setTimeout(function () {
                if (toast.parentNode) toast.parentNode.removeChild(toast);
            }, 260);
        }, esError ? 9000 : 5200);
    }

    function mostrarToast(mensaje, tipo) {
        var stack = obtenerStackToasts();
        var toast = document.createElement('div');
        toast.className = 'toast toast-' + (tipo || 'exito');
        toast.setAttribute('role', tipo === 'error' ? 'alert' : 'status');

        var texto = document.createElement('span');
        texto.className = 'toast-mensaje';
        texto.textContent = mensaje;

        var cerrar = document.createElement('button');
        cerrar.type = 'button';
        cerrar.className = 'toast-cerrar';
        cerrar.setAttribute('aria-label', 'Cerrar notificación');
        cerrar.textContent = '×';
        cerrar.addEventListener('click', function () {
            if (toast.parentNode) toast.parentNode.removeChild(toast);
        });

        toast.appendChild(texto);
        toast.appendChild(cerrar);
        stack.appendChild(toast);
        programarCierreToast(toast);
    }

    function initToastsExistentes() {
        document.querySelectorAll('#toast-stack .toast').forEach(function (toast) {
            programarCierreToast(toast);
            var btn = toast.querySelector('.toast-cerrar');
            if (btn) {
                btn.addEventListener('click', function () {
                    if (toast.parentNode) toast.parentNode.removeChild(toast);
                });
            }
        });
    }

    // ------------------------------------------------------------------
    // Modales
    // ------------------------------------------------------------------
    function modalesAbiertos() {
        return Array.prototype.slice.call(document.querySelectorAll('.modal-fondo')).filter(function (m) {
            return !m.hidden;
        });
    }

    function abrirModal(modal) {
        if (!modal) return;
        modal.hidden = false;
        document.body.style.overflow = 'hidden';
        var primerCampo = modal.querySelector('input:not([type="hidden"]):not([disabled]), textarea:not([disabled]), select:not([disabled]), button');
        if (primerCampo) {
            window.setTimeout(function () { primerCampo.focus(); }, 30);
        }
    }

    function cerrarModal(modal) {
        if (!modal) return;
        modal.hidden = true;
        if (!modalesAbiertos().length) {
            document.body.style.overflow = '';
        }
    }

    function initModales() {
        document.addEventListener('click', function (e) {
            var cerrar = e.target.closest('[data-cerrar-modal]');
            if (cerrar) {
                cerrarModal(cerrar.closest('.modal-fondo'));
                return;
            }
            if (e.target.classList && e.target.classList.contains('modal-fondo')) {
                cerrarModal(e.target);
            }
        });

        document.addEventListener('keydown', function (e) {
            if (e.key !== 'Escape') return;
            var abiertos = modalesAbiertos();
            if (abiertos.length) {
                cerrarModal(abiertos[abiertos.length - 1]);
            }
        });
    }

    // ------------------------------------------------------------------
    // Confirmaciones antes de borrar
    // ------------------------------------------------------------------
    function initConfirmaciones() {
        var modal = document.getElementById('modal-confirmar');
        if (!modal) return;
        var texto = document.getElementById('texto-confirmar');
        var titulo = document.getElementById('titulo-confirmar');
        var btnConfirmar = document.getElementById('btn-confirmar-accion');
        var formPendiente = null;

        document.querySelectorAll('form[data-confirmar]').forEach(function (form) {
            form.addEventListener('submit', function (e) {
                if (form.dataset.confirmado === '1') return;
                e.preventDefault();
                formPendiente = form;
                if (texto) texto.textContent = form.dataset.confirmar || '¿Seguro que deseas continuar?';
                if (titulo) titulo.textContent = form.dataset.tituloConfirmar || 'Confirmar eliminación';
                abrirModal(modal);
            });
        });

        if (btnConfirmar) {
            btnConfirmar.addEventListener('click', function () {
                if (!formPendiente) return;
                formPendiente.dataset.confirmado = '1';
                cerrarModal(modal);
                if (typeof formPendiente.requestSubmit === 'function') {
                    formPendiente.requestSubmit();
                } else {
                    formPendiente.submit();
                }
            });
        }

        modal.addEventListener('click', function (e) {
            if (e.target === modal) formPendiente = null;
        });
        modal.querySelectorAll('[data-cerrar-modal]').forEach(function (btn) {
            btn.addEventListener('click', function () { formPendiente = null; });
        });
    }

    // ------------------------------------------------------------------
    // Modal de nivel (crear / editar info)
    // ------------------------------------------------------------------
    function initModalNivel() {
        var modal = document.getElementById('modal-nivel');
        if (!modal) return;
        var form = document.getElementById('form-nivel');
        var titulo = document.getElementById('titulo-modal-nivel');
        var grupoNumero = document.getElementById('grupo-numero-nivel');
        var numero = document.getElementById('nivel_numero');
        var nombre = document.getElementById('nivel_nombre');
        var descripcion = document.getElementById('nivel_descripcion');

        var btnCrear = document.getElementById('btn-crear-nivel');
        if (btnCrear) {
            btnCrear.addEventListener('click', function () {
                form.action = btnCrear.dataset.action;
                form.reset();
                titulo.textContent = 'Crear Nivel';
                grupoNumero.hidden = false;
                numero.disabled = false;
                numero.value = btnCrear.dataset.siguienteNumero || '1';
                nombre.value = '';
                descripcion.value = '';
                abrirModal(modal);
            });
        }

        document.querySelectorAll('.btn-editar-nivel').forEach(function (btn) {
            btn.addEventListener('click', function () {
                form.action = btn.dataset.action;
                form.reset();
                titulo.textContent = 'Editar información del Nivel ' + (btn.dataset.numero || '');
                grupoNumero.hidden = true;
                numero.disabled = true;
                nombre.value = btn.dataset.nombre || '';
                descripcion.value = btn.dataset.descripcion || '';
                abrirModal(modal);
            });
        });
    }

    // ------------------------------------------------------------------
    // Modal de tema (crear / editar)
    // ------------------------------------------------------------------
    function initModalTema() {
        var modal = document.getElementById('modal-tema');
        if (!modal) return;
        var form = document.getElementById('form-tema');
        var titulo = document.getElementById('titulo-modal-tema');
        var subtitulo = document.getElementById('subtitulo-modal-tema');
        var input = document.getElementById('tema_titulo');

        document.querySelectorAll('.btn-nuevo-tema, .btn-editar-tema').forEach(function (btn) {
            btn.addEventListener('click', function () {
                form.action = btn.dataset.action;
                var esEdicion = btn.classList.contains('btn-editar-tema');
                titulo.textContent = esEdicion ? 'Editar tema' : 'Agregar tema';
                if (subtitulo) {
                    subtitulo.textContent = esEdicion
                        ? 'Cambia el nombre del tema.'
                        : 'Crea un nuevo tema dentro de este nivel.';
                }
                input.value = esEdicion ? (btn.dataset.titulo || '') : '';
                abrirModal(modal);
                window.setTimeout(function () { input.focus(); input.select(); }, 60);
            });
        });
    }

    // ------------------------------------------------------------------
    // Modal de video (agregar / editar)
    // ------------------------------------------------------------------
    function initModalVideo() {
        var modal = document.getElementById('modal-video');
        if (!modal) return;
        var form = document.getElementById('form-video');
        if (!form) return;
        var tituloModal = document.getElementById('titulo-modal-video');
        var subtituloModal = document.getElementById('subtitulo-modal-video');
        var tituloInput = document.getElementById('video_titulo');
        var urlInput = document.getElementById('video_url');
        var archivoInput = document.getElementById('video_archivo');
        var grupoUrl = document.getElementById('grupo-video-url');
        var grupoArchivo = document.getElementById('grupo-video-archivo');
        var notaActual = document.getElementById('nota-video-actual');
        var radios = form.querySelectorAll('input[name="video_fuente"]');
        var error = document.getElementById('error-video');

        function mostrarError(mensaje) {
            if (!error) return;
            error.textContent = mensaje || '';
            error.hidden = !mensaje;
        }

        function limpiarError() {
            mostrarError('');
        }

        function fuenteSeleccionada() {
            var marcado = form.querySelector('input[name="video_fuente"]:checked');
            return marcado ? marcado.value : 'url';
        }

        function aplicarFuente() {
            var fuente = fuenteSeleccionada();
            var esEdicion = form.dataset.modo === 'editar';
            if (grupoUrl) grupoUrl.hidden = fuente !== 'url';
            if (grupoArchivo) grupoArchivo.hidden = fuente !== 'archivo';
            if (urlInput) urlInput.required = fuente === 'url';
            if (archivoInput) {
                archivoInput.disabled = fuente !== 'archivo';
                archivoInput.required = fuente === 'archivo' && !esEdicion;
            }
            if (fuente === 'url' && notaActual) notaActual.hidden = true;
            if (fuente === 'archivo' && esEdicion && form.dataset.videoActual && notaActual) {
                notaActual.hidden = false;
                notaActual.textContent = 'Video actual: ' + form.dataset.videoActual + '. Si no seleccionas un archivo nuevo, se conserva el actual.';
            } else if (notaActual) {
                notaActual.hidden = true;
            }
        }

        radios.forEach(function (radio) {
            radio.addEventListener('change', function () {
                limpiarError();
                aplicarFuente();
            });
        });

        if (tituloInput) tituloInput.addEventListener('input', limpiarError);
        if (urlInput) urlInput.addEventListener('input', limpiarError);
        if (archivoInput) archivoInput.addEventListener('change', limpiarError);

        form.addEventListener('submit', function (e) {
            limpiarError();
            var titulo = (tituloInput ? tituloInput.value : '').trim();
            if (!titulo) {
                e.preventDefault();
                mostrarError('El título del video es obligatorio.');
                if (tituloInput) tituloInput.focus();
                return;
            }
            var fuente = fuenteSeleccionada();
            var esEdicion = form.dataset.modo === 'editar';
            if (fuente === 'url') {
                var url = (urlInput ? urlInput.value : '').trim();
                if (!url) {
                    e.preventDefault();
                    mostrarError('Pega un enlace de video válido (YouTube, Vimeo, Google Drive o URL .mp4).');
                    if (urlInput) urlInput.focus();
                    return;
                }
                if (!/^https?:\/\//i.test(url)) {
                    e.preventDefault();
                    mostrarError('El enlace del video debe comenzar con http:// o https://.');
                    if (urlInput) urlInput.focus();
                    return;
                }
                if (url.length > 500) {
                    e.preventDefault();
                    mostrarError('El enlace del video es demasiado largo (máximo 500 caracteres).');
                    if (urlInput) urlInput.focus();
                    return;
                }
            } else {
                var tieneArchivo = archivoInput && archivoInput.files && archivoInput.files.length > 0;
                if (!tieneArchivo && !esEdicion) {
                    e.preventDefault();
                    mostrarError('Selecciona un archivo de video (MP4, WEBM o MOV).');
                    if (archivoInput) archivoInput.focus();
                    return;
                }
            }
        });

        document.querySelectorAll('.btn-agregar-video').forEach(function (btn) {
            btn.addEventListener('click', function () {
                form.reset();
                form.action = btn.dataset.action || '';
                form.dataset.modo = 'agregar';
                form.dataset.videoActual = '';
                if (tituloModal) tituloModal.textContent = 'Agregar video';
                if (subtituloModal) subtituloModal.textContent = btn.dataset.temaTitulo ? 'Tema: ' + btn.dataset.temaTitulo : '';
                if (tituloInput) tituloInput.value = '';
                if (urlInput) urlInput.value = '';
                if (archivoInput) archivoInput.value = '';
                limpiarError();
                var radioUrl = form.querySelector('input[name="video_fuente"][value="url"]');
                if (radioUrl) radioUrl.checked = true;
                aplicarFuente();
                abrirModal(modal);
            });
        });

        document.querySelectorAll('.btn-editar-video').forEach(function (btn) {
            btn.addEventListener('click', function () {
                form.reset();
                form.action = btn.dataset.action || '';
                form.dataset.modo = 'editar';
                var actual = btn.dataset.videoUrl || '';
                form.dataset.videoActual = actual;
                if (tituloModal) tituloModal.textContent = 'Editar video';
                if (subtituloModal) subtituloModal.textContent = btn.dataset.temaTitulo ? 'Tema: ' + btn.dataset.temaTitulo : '';
                if (tituloInput) tituloInput.value = btn.dataset.titulo || '';
                limpiarError();
                if (/^https?:\/\//i.test(actual)) {
                    var radioUrl = form.querySelector('input[name="video_fuente"][value="url"]');
                    if (radioUrl) radioUrl.checked = true;
                    if (urlInput) urlInput.value = actual;
                } else {
                    var radioArchivo = form.querySelector('input[name="video_fuente"][value="archivo"]');
                    if (radioArchivo) radioArchivo.checked = true;
                    if (urlInput) urlInput.value = '';
                }
                aplicarFuente();
                abrirModal(modal);
            });
        });

        limpiarError();
    }

    // ------------------------------------------------------------------
    // Selector de actividades del banco (agregar a tema / actividad final)
    // ------------------------------------------------------------------
    function initSelectorActividades() {
        var modal = document.getElementById('modal-actividades');
        if (!modal) return;
        var datosEl = document.getElementById('datos-actividades');
        var actividades = [];
        try {
            actividades = JSON.parse(datosEl ? datosEl.textContent : '[]') || [];
        } catch (err) {
            actividades = [];
        }

        var form = document.getElementById('form-actividades');
        var titulo = document.getElementById('titulo-modal-actividades');
        var subtitulo = document.getElementById('subtitulo-modal-actividades');
        var buscador = document.getElementById('buscar-actividad');
        var lista = document.getElementById('lista-actividades');
        var error = document.getElementById('error-actividades');
        var btnConfirmar = document.getElementById('btn-confirmar-actividades');

        var estado = { modo: 'multiple', excluidas: {}, actual: '', seleccionados: {} };

        function normalizar(texto) {
            return String(texto || '')
                .toLowerCase()
                .normalize('NFD')
                .replace(/[\u0300-\u036f]/g, '')
                .trim();
        }

        function renderLista() {
            var filtro = normalizar(buscador.value);
            lista.innerHTML = '';
            var filtradas = actividades.filter(function (a) {
                if (!filtro) return true;
                return normalizar(a.titulo).indexOf(filtro) !== -1 ||
                    normalizar(a.nivel_texto).indexOf(filtro) !== -1;
            });

            if (!filtradas.length) {
                var vacio = document.createElement('p');
                vacio.className = 'sin-resultados';
                vacio.textContent = actividades.length
                    ? 'No se encontraron actividades con ese nombre.'
                    : 'Este módulo aún no tiene actividades en el banco.';
                lista.appendChild(vacio);
                return;
            }

            filtradas.forEach(function (a) {
                var excluida = estado.modo === 'multiple' && !!estado.excluidas[String(a.id)];
                var label = document.createElement('label');
                label.className = 'fila-actividad' + (excluida ? ' deshabilitada' : '');

                var input = document.createElement('input');
                input.type = estado.modo === 'multiple' ? 'checkbox' : 'radio';
                input.name = estado.modo === 'multiple' ? 'actividad_ids' : 'actividad_id';
                input.value = String(a.id);
                input.disabled = excluida;
                if (estado.modo === 'multiple' && estado.seleccionados[String(a.id)]) {
                    input.checked = true;
                }
                if (estado.modo === 'single' && String(a.id) === String(estado.actual)) {
                    input.checked = true;
                }
                input.addEventListener('change', function () {
                    if (error) error.textContent = '';
                    if (estado.modo === 'multiple') {
                        if (input.checked) {
                            estado.seleccionados[String(a.id)] = true;
                        } else {
                            delete estado.seleccionados[String(a.id)];
                        }
                    } else if (input.checked) {
                        estado.actual = String(a.id);
                    }
                });

                var textos = document.createElement('span');
                textos.className = 'fila-actividad-textos';

                var nombre = document.createElement('strong');
                nombre.textContent = a.titulo || ('Actividad ' + a.id);

                var meta = document.createElement('small');
                var partes = [];
                if (a.nivel_texto) partes.push(a.nivel_texto);
                partes.push((a.preguntas || 0) + (a.preguntas === 1 ? ' pregunta' : ' preguntas'));
                if (a.activo === false) partes.push('Inactiva');
                if (excluida) partes.push('Ya está en la secuencia del módulo');
                meta.textContent = partes.join(' • ');

                textos.appendChild(nombre);
                textos.appendChild(meta);
                label.appendChild(input);
                label.appendChild(textos);
                lista.appendChild(label);
            });
        }

        function abrirSelector(config) {
            form.reset();
            form.action = config.action;
            estado.modo = config.modo;
            estado.excluidas = config.excluidas || {};
            estado.actual = config.actual || '';
            estado.seleccionados = {};
            titulo.textContent = config.titulo;
            subtitulo.textContent = config.subtitulo || '';
            btnConfirmar.textContent = config.textoBoton;
            if (error) error.textContent = '';
            buscador.value = '';
            renderLista();
            abrirModal(modal);
            window.setTimeout(function () { buscador.focus(); }, 60);
        }

        document.querySelectorAll('.btn-agregar-actividad').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var excluidas = {};
                try {
                    (JSON.parse(btn.dataset.ids || '[]') || []).forEach(function (id) {
                        excluidas[String(id)] = true;
                    });
                } catch (err) {
                    excluidas = {};
                }
                abrirSelector({
                    action: btn.dataset.action,
                    modo: 'multiple',
                    excluidas: excluidas,
                    titulo: 'Agregar actividades',
                    subtitulo: (btn.dataset.temaTitulo ? 'Tema: ' + btn.dataset.temaTitulo + '. ' : '') +
                        'Selecciona una o varias actividades del banco; se agregarán al final de la secuencia.',
                    textoBoton: 'Agregar a la secuencia'
                });
            });
        });

        document.querySelectorAll('.btn-seleccionar-final').forEach(function (btn) {
            btn.addEventListener('click', function () {
                abrirSelector({
                    action: btn.dataset.action,
                    modo: 'single',
                    actual: btn.dataset.actual || '',
                    titulo: 'Seleccionar Actividad Final',
                    subtitulo: 'Elige la actividad del banco que evaluará todo el nivel.',
                    textoBoton: 'Asignar como Actividad Final'
                });
            });
        });

        buscador.addEventListener('input', renderLista);

        form.addEventListener('submit', function (e) {
            var marcados = form.querySelectorAll('input[name="' + (estado.modo === 'multiple' ? 'actividad_ids' : 'actividad_id') + '"]:checked');
            if (!marcados.length) {
                e.preventDefault();
                if (error) {
                    error.textContent = estado.modo === 'multiple'
                        ? 'Selecciona al menos una actividad.'
                        : 'Selecciona una actividad para asignarla como Actividad Final.';
                }
            }
        });
    }

    // ------------------------------------------------------------------
    // Acordeones de temas
    // ------------------------------------------------------------------
    function initAcordeones() {
        document.querySelectorAll('.tema-card').forEach(function (card) {
            var toggle = card.querySelector('.tema-toggle');
            var cuerpo = card.querySelector('.tema-cuerpo');
            if (!toggle || !cuerpo) return;

            function aplicarEstado(abierto) {
                card.classList.toggle('abierto', abierto);
                cuerpo.hidden = !abierto;
                toggle.setAttribute('aria-expanded', abierto ? 'true' : 'false');
            }

            toggle.addEventListener('click', function () {
                aplicarEstado(!card.classList.contains('abierto'));
            });
        });
    }

    // ------------------------------------------------------------------
    // Drag & drop genérico para listas ordenables
    // ------------------------------------------------------------------
    function getAfterElement(container, y, selector) {
        var elementos = Array.prototype.slice.call(container.querySelectorAll(selector + ':not(.arrastrando)'));
        return elementos.reduce(function (closest, child) {
            var box = child.getBoundingClientRect();
            var offset = y - box.top - box.height / 2;
            if (offset < 0 && offset > closest.offset) {
                return { offset: offset, element: child };
            }
            return closest;
        }, { offset: Number.NEGATIVE_INFINITY, element: null }).element;
    }

    function initDragLista(lista, opciones) {
        if (!lista) return;
        var selector = opciones.itemSelector;
        var handleSelector = opciones.handleSelector || '.drag-handle';
        var arrastrado = null;
        var ordenInicial = '';

        function idsActuales() {
            return Array.prototype.slice.call(lista.querySelectorAll(selector)).map(function (el) {
                return el.dataset.id;
            });
        }

        function guardarOrden() {
            var ids = idsActuales();
            if (ids.join(',') === ordenInicial) return;
            var payload = {};
            payload[opciones.parentKey] = Number(opciones.parentId);
            payload.orden = ids.map(function (id) { return Number(id); });

            fetch(opciones.url, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRF-Token': csrfToken
                },
                credentials: 'same-origin',
                body: JSON.stringify(payload)
            })
                .then(function (resp) {
                    return resp.json().catch(function () { return {}; }).then(function (data) {
                        if (!resp.ok || !data.ok) {
                            throw new Error((data && data.error) || 'No se pudo guardar el orden.');
                        }
                        return data;
                    });
                })
                .then(function () {
                    if (typeof opciones.onOrder === 'function') opciones.onOrder(ids);
                    mostrarToast(opciones.mensajeExito || 'Orden actualizado.', 'exito');
                })
                .catch(function (err) {
                    mostrarToast((err && err.message) || 'No se pudo guardar el orden. Recargando…', 'error');
                    window.setTimeout(function () { window.location.reload(); }, 1400);
                });
        }

        lista.querySelectorAll(selector).forEach(function (item) {
            var handle = item.querySelector(handleSelector);
            if (!handle) return;
            item.draggable = false;

            handle.addEventListener('mousedown', function () {
                item.draggable = true;
            });
            handle.addEventListener('mouseup', function () {
                if (!arrastrado) item.draggable = false;
            });
            handle.addEventListener('touchstart', function () {
                item.draggable = true;
            }, { passive: true });

            item.addEventListener('dragstart', function (e) {
                arrastrado = item;
                ordenInicial = idsActuales().join(',');
                item.classList.add('arrastrando');
                e.dataTransfer.effectAllowed = 'move';
                try {
                    e.dataTransfer.setData('text/plain', item.dataset.id || '');
                } catch (err) { /* ignorar */ }
            });

            item.addEventListener('dragend', function () {
                if (!arrastrado) return;
                item.classList.remove('arrastrando');
                item.draggable = false;
                arrastrado = null;
                guardarOrden();
            });
        });

        lista.addEventListener('dragover', function (e) {
            if (!arrastrado) return;
            e.preventDefault();
            e.dataTransfer.dropEffect = 'move';
            var after = getAfterElement(lista, e.clientY, selector);
            if (after === arrastrado) return;
            if (after == null) {
                lista.appendChild(arrastrado);
            } else {
                lista.insertBefore(arrastrado, after);
            }
        });

        lista.addEventListener('drop', function (e) {
            if (arrastrado) e.preventDefault();
        });
    }

    function initDrags() {
        document.querySelectorAll('[data-lista-niveles]').forEach(function (lista) {
            initDragLista(lista, {
                itemSelector: '.tarjeta-nivel',
                url: lista.dataset.url,
                parentKey: 'modulo_id',
                parentId: lista.dataset.padreId,
                mensajeExito: 'Orden de los niveles actualizado.'
            });
        });

        document.querySelectorAll('[data-lista-temas]').forEach(function (lista) {
            initDragLista(lista, {
                itemSelector: '.tema-card',
                url: lista.dataset.url,
                parentKey: 'nivel_id',
                parentId: lista.dataset.padreId,
                mensajeExito: 'Orden de los temas actualizado.'
            });
        });

        document.querySelectorAll('[data-lista-items]').forEach(function (lista) {
            initDragLista(lista, {
                itemSelector: '.item-secuencia',
                url: lista.dataset.url,
                parentKey: 'tema_id',
                parentId: lista.dataset.padreId,
                mensajeExito: 'Orden de la secuencia actualizado.',
                onOrder: function () {
                    lista.querySelectorAll('.item-secuencia').forEach(function (fila, idx) {
                        var num = fila.querySelector('.numero-paso');
                        if (num) num.textContent = String(idx + 1);
                    });
                }
            });
        });
    }

    document.addEventListener('DOMContentLoaded', function () {
        initToastsExistentes();
        initModales();
        initConfirmaciones();
        initModalNivel();
        initModalTema();
        initModalVideo();
        initSelectorActividades();
        initAcordeones();
        initDrags();
    });

    window.NivelesAdmin = {
        mostrarToast: mostrarToast,
        abrirModal: abrirModal,
        cerrarModal: cerrarModal
    };
})();
