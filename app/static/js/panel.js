// Panel del administrador y del cliente: menú lateral, tema y buscador de tablas
(() => {
    const panel = document.getElementById('panel');
    const guardar = (clave, valor) => { try { localStorage.setItem(clave, valor); } catch (e) { } };
    const esCelular = () => matchMedia('(max-width: 900px)').matches;

    try { if (localStorage.getItem('panel-mini') === '1') panel.classList.add('mini'); } catch (e) { }

    document.getElementById('sidebar-toggle').addEventListener('click', () => {
        if (esCelular()) panel.classList.toggle('mobile-open');
        else guardar('panel-mini', panel.classList.toggle('mini') ? '1' : '0');
    });
    document.getElementById('sidebar-backdrop').addEventListener('click', () => panel.classList.remove('mobile-open'));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') panel.classList.remove('mobile-open'); });

    document.getElementById('tema-btn').addEventListener('click', () => {
        const raiz = document.documentElement;
        if (raiz.dataset.theme === 'dark') delete raiz.dataset.theme;
        else raiz.dataset.theme = 'dark';
        guardar('panel-tema', raiz.dataset.theme || 'light');
    });

    const buscar = document.getElementById('buscar');
    if (buscar) {
        // Sin tildes ni mayúsculas, para que "revision" encuentre "Revisión"
        const limpiar = (texto) => texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
        const filas = [...document.querySelectorAll('#tabla tbody tr')];
        const filtrar = () => {
            const texto = limpiar(buscar.value.trim());
            filas.forEach((fila) => { fila.hidden = !limpiar(fila.textContent).includes(texto); });
            document.getElementById('sin-resultados').hidden = filas.some((fila) => !fila.hidden);
        };
        buscar.addEventListener('input', filtrar);
        filtrar();
    }

    // Revisa los archivos al elegirlos, para no esperar una subida que el servidor va a rechazar
    document.addEventListener('change', (e) => {
        const campo = e.target;
        if (!campo.matches('input[type="file"][data-maximo-mb]')) return;
        const maximo = Number(campo.dataset.maximoMb);
        const elegidos = [...campo.files];
        let problema = '';
        if (campo.accept && elegidos.some((a) => !a.name.toLowerCase().endsWith('.pdf'))) problema = 'El archivo debe ser un PDF.';
        else if (elegidos.reduce((suma, a) => suma + a.size, 0) > maximo * 1024 * 1024) problema = `El máximo es ${maximo} MB en total.`;
        campo.setCustomValidity(problema);
        campo.reportValidity();
    });

    const contenido = document.querySelector('.content');
    const direccion = contenido.dataset.refrescar;

    // Ventana emergente de nueva solicitud. Al cerrarla se conserva lo escrito.
    const ventana = document.getElementById('ventana-solicitud');
    if (ventana) {
        document.addEventListener('click', (e) => {
            if (e.target.closest('[data-cerrar-ventana]')) ventana.close();
            if (!e.target.closest('[data-abrir-solicitud]') || e.ctrlKey || e.metaKey) return;
            e.preventDefault();
            panel.classList.remove('mobile-open');
            ventana.showModal();
        });
        if ('abierta' in ventana.dataset) {
            // La página se abrió en /nueva: se deja la dirección de la lista para que al actualizar no vuelva a salir
            history.replaceState(null, '', direccion);
            ventana.showModal();
        }
    }

    // Cada 30 segundos trae los cambios de estado sin recargar la página ni tocar la ventana emergente
    if (direccion) {
        setInterval(async () => {
            try {
                const respuesta = await fetch(direccion);
                if (respuesta.redirected) { location.reload(); return; }  // la sesión terminó
                if (!respuesta.ok) return;
                const nueva = new DOMParser().parseFromString(await respuesta.text(), 'text/html');
                const html = nueva.querySelector('.content').innerHTML;
                if (html !== contenido.innerHTML) contenido.innerHTML = html;
                const cantidades = nueva.querySelectorAll('.cuenta');
                document.querySelectorAll('.cuenta').forEach((c, i) => { c.textContent = cantidades[i].textContent; });
            } catch (e) { /* sin conexión: se intenta de nuevo en la próxima vuelta */ }
        }, 30000);
    }
})();
