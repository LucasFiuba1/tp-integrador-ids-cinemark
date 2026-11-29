"""Pruebas del reporte de ventas en PDF del backoffice (deseable del enunciado) y de la página de error común.

El PDF se arma en el frontend con las respuestas de GET /api/admin/dashboards/<tablero>, simuladas acá con las de
test_dashboards.py (RESPUESTAS).
"""
import re
import zlib
from datetime import datetime
from unittest.mock import patch

import pytest
from flask import abort

from src.frontend.reporte_pdf import generar_reporte_ventas
from src.tests.test_dashboards import RESPUESTAS

RUTA_PDF = "/admin/dashboards/reporte.pdf"
LLAMAR = "src.frontend.routes.backoffice.llamar"
# Las franjas de la API no traen etiqueta ni porcentaje en RESPUESTAS: se completan como las manda el backend.
FRANJAS = [dict(fila, etiqueta=f"{fila['hora_desde']} a {fila['hora_hasta']} h", porcentaje=25.0)
           for fila in RESPUESTAS["/api/admin/dashboards/franjas-horarias"]]
API = dict(RESPUESTAS, **{"/api/admin/dashboards/franjas-horarias": FRANJAS})


def _datos(**cambios):
    datos = {
        "desde": "2026-11-01",
        "hasta": "2026-11-07",
        "local": "Paradiso Centro",
        "generado": datetime(2026, 11, 8, 10, 30),
        "resumen": API["/api/admin/dashboards/resumen"],
        "ventas_genero": API["/api/admin/dashboards/ventas-genero"],
        "franjas_horarias": FRANJAS,
        "ocupacion": API["/api/admin/dashboards/ocupacion"],
        "cancelaciones": API["/api/admin/dashboards/cancelaciones"],
    }
    datos.update(cambios)
    return datos


def _texto_del_pdf(contenido):
    """Junta el texto de los operadores Tj de todas las páginas (fpdf2 comprime cada página con zlib)."""
    textos = []
    for flujo in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", contenido, re.S):
        try:
            pagina = zlib.decompress(flujo).decode("latin-1")
        except zlib.error:
            continue
        textos += re.findall(r"\((.*?)\) Tj", pagina)
    return " ".join(textos)


@pytest.fixture
def api():
    with patch(LLAMAR, side_effect=lambda metodo, ruta, params=None: (API.get(ruta), None)) as llamar:
        yield llamar


# --- generación del PDF ---
def test_generar_reporte_devuelve_un_pdf_con_los_tableros():
    contenido = generar_reporte_ventas(_datos())
    texto = _texto_del_pdf(contenido)
    assert contenido.startswith(b"%PDF-")
    for esperado in ("CINE PARADISO", "Reporte de ventas", "01/11/2026 al 07/11/2026", "Paradiso Centro",
                     "1.742", "$4.820.000", "VENTAS POR G\xc9NERO", "Drama", "$2.750.000", "18 a 20 h",
                     "La noche del tel\xf3n", "73,6 %", "C\xf3digo Medianoche", "6 %", "P\xe1gina 1 de 2", "P\xe1gina 2 de 2"):
        assert esperado in texto


def test_generar_reporte_sin_datos_muestra_los_estados_vacios():
    vacio = {"valor": None, "anterior": None, "variacion": None}
    contenido = generar_reporte_ventas(_datos(
        resumen={clave: vacio for clave in ("entradas", "ingresos", "ocupacion", "cancelaciones")},
        ventas_genero=[], franjas_horarias=[], ocupacion={"por_pelicula": [], "por_funcion": []},
        cancelaciones={"por_pelicula": [], "por_periodo": []},
    ))
    texto = _texto_del_pdf(contenido)
    assert texto.count("Sin datos") == 4
    assert texto.count("Todav\xeda no hay datos para este per\xedodo.") == 5


def test_generar_reporte_tolera_caracteres_fuera_de_latin1_y_parte_en_paginas():
    funcion = {"pelicula": "千と千尋 “Chihiro” – 2001", "local": "Centro", "sala": "Sala 1",
               "fecha_hora": "2026-11-03T20:30:00", "vendidas": 4, "capacidad": 10, "ocupacion": 40.0}
    contenido = generar_reporte_ventas(_datos(ocupacion={"por_pelicula": [], "por_funcion": [funcion] * 80}))
    texto = _texto_del_pdf(contenido)
    assert '???? "Chihiro" - 2001' in texto
    # 80 funciones no entran en una hoja: la tabla sigue en las siguientes y todas llevan el total en el pie.
    assert "P\xe1gina 4 de 4" in texto


# --- ruta del backoffice ---
def test_reporte_sin_sesion_redirige_al_login(cliente_frontend):
    respuesta = cliente_frontend.get(RUTA_PDF)
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"] == "/ingresar"


def test_reporte_con_rol_cliente_devuelve_403(cliente_logueado):
    assert cliente_logueado.get(RUTA_PDF).status_code == 403


def test_reporte_descarga_el_pdf_con_los_filtros(cliente_admin, api):
    respuesta = cliente_admin.get(f"{RUTA_PDF}?desde=2026-11-01&hasta=2026-11-07&local_id=1")
    assert respuesta.status_code == 200
    assert respuesta.mimetype == "application/pdf"
    assert respuesta.headers["Content-Disposition"] == (
        'attachment; filename="reporte-ventas-2026-11-01-al-2026-11-07.pdf"')
    assert respuesta.data.startswith(b"%PDF-")
    assert "Paradiso Centro" in _texto_del_pdf(respuesta.data)
    parametros = {"desde": "2026-11-01T00:00:00", "hasta": "2026-11-07T23:59:59", "local_id": "1"}
    pedidos = [llamada.args[1] for llamada in api.call_args_list if llamada.kwargs.get("params") == parametros]
    assert len(pedidos) == 5


def test_reporte_sin_local_dice_todos_los_locales(cliente_admin, api):
    respuesta = cliente_admin.get(RUTA_PDF)
    assert "Todos los locales" in _texto_del_pdf(respuesta.data)


@pytest.mark.parametrize("consulta", ["desde=ayer", "desde=2026-11-09&hasta=2026-11-01"])
def test_reporte_con_filtros_invalidos_vuelve_a_los_dashboards(cliente_admin, api, consulta):
    respuesta = cliente_admin.get(f"{RUTA_PDF}?{consulta}")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].startswith("/admin/dashboards?")
    with cliente_admin.session_transaction() as sesion:
        assert ("error", "No se pudo generar el PDF. Revisá los filtros e intentá de nuevo.") in sesion["_flashes"]


def test_reporte_con_backend_caido_vuelve_a_los_dashboards(cliente_admin):
    caido = {"status": 503, "codigo": "BACKEND_NO_DISPONIBLE", "mensaje": "No se pudo conectar con el servidor."}
    with patch(LLAMAR, return_value=(None, caido)):
        respuesta = cliente_admin.get(RUTA_PDF)
    assert respuesta.status_code == 302
    with cliente_admin.session_transaction() as sesion:
        mensajes = [mensaje for _, mensaje in sesion["_flashes"]]
    assert mensajes == ["No se pudo conectar con el servidor.",
                        "No se pudo generar el PDF. Revisá los filtros e intentá de nuevo."]


def test_dashboards_muestra_el_boton_de_descarga_con_los_filtros(cliente_admin, api):
    html = cliente_admin.get("/admin/dashboards?desde=2026-11-01&hasta=2026-11-07").get_data(as_text=True)
    assert 'href="/admin/dashboards/reporte.pdf?desde=2026-11-01&amp;hasta=2026-11-07&amp;local_id="' in html
    assert ">Descargar PDF</a>" in html


def test_dashboards_con_filtros_invalidos_no_ofrece_el_pdf(cliente_admin, api):
    html = cliente_admin.get("/admin/dashboards?desde=ayer").get_data(as_text=True)
    assert "Descargar PDF" not in html


# --- página de error común ---
@pytest.mark.parametrize("codigo, titulo", [
    (404, "No encontramos esa página"),
    (405, "Esa acción no está disponible acá"),
])
def test_pagina_de_error_muestra_codigo_titulo_y_vuelta_a_la_cartelera(cliente_frontend, codigo, titulo):
    respuesta = cliente_frontend.get("/no-existe") if codigo == 404 else cliente_frontend.put("/ingresar")
    html = respuesta.get_data(as_text=True)
    assert respuesta.status_code == codigo
    assert f'<span class="pagina-error-codigo">{codigo}</span>' in html
    assert f'<h1 id="titulo-error">{titulo}</h1>' in html
    assert 'href="/">Ir a la cartelera</a>' in html


def test_pagina_403_sin_sesion_ofrece_ingresar_y_al_admin_el_backoffice(cliente_frontend, app_frontend):
    @app_frontend.get("/prohibida")
    def prohibida():
        abort(403)

    respuesta = cliente_frontend.get("/prohibida")
    html = respuesta.get_data(as_text=True)
    assert respuesta.status_code == 403
    assert "No tenés permiso para ver esta página" in html
    assert 'href="/ingresar">Ingresar</a>' in html and "Ir al backoffice" not in html
    with cliente_frontend.session_transaction() as sesion:
        sesion.update(token="token-admin", rol="admin")
    html = cliente_frontend.get("/no-existe").get_data(as_text=True)
    assert 'href="/admin/">Ir al backoffice</a>' in html and ">Ingresar</a>" not in html


def test_error_inesperado_muestra_la_pagina_500(app_frontend):
    app_frontend.config["PROPAGATE_EXCEPTIONS"] = False

    @app_frontend.get("/rota")
    def rota():
        raise RuntimeError("falla de prueba")

    respuesta = app_frontend.test_client().get("/rota")
    assert respuesta.status_code == 500
    assert "Algo salió mal de nuestro lado" in respuesta.get_data(as_text=True)
    assert "falla de prueba" not in respuesta.get_data(as_text=True)
