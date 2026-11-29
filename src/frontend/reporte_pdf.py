"""Reporte de ventas en PDF del backoffice (deseable del enunciado: "PDF de ventas").

Se arma en el frontend con los mismos datos JSON que muestran los dashboards (GET /api/admin/dashboards/<tablero>),
así la API sigue respondiendo solo JSON. `generar_reporte_ventas(datos)` recibe un dict y devuelve los bytes del PDF.

fpdf2 se usa como cualquier librería (llamando a sus funciones sobre el documento): no se define ninguna clase.
Las fuentes estándar del PDF (Helvetica) solo traen Latin-1: los textos que vienen de la base o de TMDB se pasan
por `_texto`, que reemplaza comillas y guiones tipográficos y cambia por "?" lo que no se pueda dibujar.
"""
from datetime import datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace

from src.frontend.filtros import fecha_hora, numero, precio

FUENTE = "Helvetica"
MARGEN = 15  # mm
ALTO_LINEA = 7
# Colores de la marca (tokens.css) en RGB: el PDF va sobre papel blanco, así que el texto es oscuro.
ROJO = (224, 51, 42)
OSCURO = (20, 18, 15)
GRIS = (110, 104, 97)
GRIS_CLARO = (243, 241, 238)
BLANCO = (255, 255, 255)
ESTILO_ENCABEZADO = FontFace(emphasis="BOLD", color=BLANCO, fill_color=OSCURO)
REEMPLAZOS_TIPOGRAFICOS = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
                           "…": "...", "·": "-"}


def _texto(valor):
    """Convierte cualquier valor en texto que las fuentes estándar del PDF puedan dibujar."""
    texto = "" if valor is None else str(valor)
    for original, reemplazo in REEMPLAZOS_TIPOGRAFICOS.items():
        texto = texto.replace(original, reemplazo)
    return texto.encode("latin-1", "replace").decode("latin-1")


def _o_sin_datos(valor, formato):
    """Los indicadores sin datos en el período llegan como None (ver GET /api/admin/dashboards/resumen)."""
    return "Sin datos" if valor is None else formato(valor)


def _porcentaje(valor):
    return _o_sin_datos(valor, lambda cantidad: f"{numero(cantidad)} %")


def _fecha_corta(texto_iso):
    """2026-11-03 -> 03/11/2026 (las fechas del filtro llegan como YYYY-MM-DD)."""
    try:
        return datetime.fromisoformat(texto_iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return texto_iso


def _variacion(indicador, unidad):
    variacion = indicador.get("variacion")
    if variacion is None:
        return "Sin comparación"
    signo = "+" if variacion > 0 else ""
    return f"{signo}{numero(variacion)}{unidad} vs. período anterior"


def _encabezado(pdf, datos):
    pdf.set_fill_color(*ROJO)
    pdf.rect(0, 0, pdf.w, 32, style="F")
    pdf.set_text_color(*BLANCO)
    pdf.set_xy(MARGEN, 9)
    pdf.set_font(FUENTE, "B", 20)
    pdf.cell(0, 9, "CINE PARADISO", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font(FUENTE, "", 11)
    pdf.cell(0, 6, "Reporte de ventas", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_y(40)
    pdf.set_text_color(*OSCURO)
    pdf.set_font(FUENTE, "", 10)
    periodo = f"Período: {_fecha_corta(datos['desde'])} al {_fecha_corta(datos['hasta'])}"
    pdf.cell(0, 5, _texto(f"{periodo}   |   Local: {datos['local']}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(*GRIS)
    pdf.cell(0, 5, _texto(f"Generado el {datos['generado']:%d/%m/%Y a las %H:%M}"),
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)


def _tarjetas_resumen(pdf, resumen):
    # (título, clave del resumen, formato del valor, unidad de la variación)
    indicadores = (
        ("Entradas vendidas", "entradas", numero, " %"),
        ("Ingresos", "ingresos", precio, " %"),
        ("Ocupación promedio", "ocupacion", _porcentaje, " pts"),
        ("Compras canceladas", "cancelaciones", _porcentaje, " pts"),
    )
    tarjetas = [
        (titulo, _o_sin_datos(resumen[clave]["valor"], formato), _variacion(resumen[clave], unidad))
        for titulo, clave, formato, unidad in indicadores
    ]
    separacion = 4
    ancho = (pdf.epw - separacion * (len(tarjetas) - 1)) / len(tarjetas)
    arriba = pdf.get_y()
    for indice, (titulo, valor, detalle) in enumerate(tarjetas):
        izquierda = MARGEN + indice * (ancho + separacion)
        pdf.set_fill_color(*GRIS_CLARO)
        pdf.rect(izquierda, arriba, ancho, 24, style="F")
        pdf.set_fill_color(*ROJO)
        pdf.rect(izquierda, arriba, 1.2, 24, style="F")
        pdf.set_xy(izquierda + 4, arriba + 3)
        pdf.set_font(FUENTE, "B", 7)
        pdf.set_text_color(*GRIS)
        pdf.cell(ancho - 6, 4, _texto(titulo.upper()))
        pdf.set_xy(izquierda + 4, arriba + 8)
        pdf.set_font(FUENTE, "B", 14)
        pdf.set_text_color(*OSCURO)
        pdf.cell(ancho - 6, 7, _texto(valor))
        pdf.set_xy(izquierda + 4, arriba + 17)
        pdf.set_font(FUENTE, "", 6.5)
        pdf.set_text_color(*GRIS)
        pdf.cell(ancho - 6, 4, _texto(detalle))
    pdf.set_y(arriba + 24 + 8)


def _seccion(pdf, titulo, nota, columnas, filas):
    """Título, nota y tabla. columnas: [(título, clave, ancho relativo, alineación, formato)]."""
    if pdf.get_y() > pdf.h - 60:  # que el título no quede solo al pie de la página
        pdf.add_page()
    pdf.set_text_color(*OSCURO)
    pdf.set_font(FUENTE, "B", 13)
    pdf.cell(0, 8, _texto(titulo.upper()), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font(FUENTE, "", 8.5)
    pdf.set_text_color(*GRIS)
    pdf.cell(0, 5, _texto(nota), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)
    if not filas:
        pdf.set_font(FUENTE, "I", 9)
        pdf.cell(0, ALTO_LINEA, "Todavía no hay datos para este período.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(6)
        return
    pdf.set_text_color(*OSCURO)
    pdf.set_font(FUENTE, "", 9)
    pdf.set_fill_color(*BLANCO)  # las filas pares usan el relleno actual: sin esto heredan el rojo de las tarjetas
    with pdf.table(
        col_widths=tuple(columna[2] for columna in columnas),
        text_align=tuple(columna[3] for columna in columnas),
        headings_style=ESTILO_ENCABEZADO,
        cell_fill_color=GRIS_CLARO,
        cell_fill_mode="ROWS",
        line_height=ALTO_LINEA,
        borders_layout="NONE",
        padding=(1, 2),
    ) as tabla:
        encabezado = tabla.row()
        for columna in columnas:
            encabezado.cell(_texto(columna[0]))
        for fila in filas:
            renglon = tabla.row()
            for _titulo, clave, _ancho, _alineacion, formato in columnas:
                renglon.cell(_texto(formato(fila.get(clave))))
    pdf.ln(8)


def _texto_tal_cual(valor):
    return "-" if valor is None else valor


def _pie_de_paginas(pdf):
    """Número de página en todas las hojas: se recorren al final porque recién ahí se sabe el total."""
    total = pdf.page
    pdf.set_auto_page_break(False)
    for pagina in range(1, total + 1):
        pdf.page = pagina
        # fpdf2 no vuelve a escribir la fuente si cree que ya está elegida, pero cada hoja terminó con la suya
        # (por ejemplo, cursiva): vaciar la familia la obliga a fijarla de nuevo en esta hoja.
        pdf.font_family = ""
        pdf.set_xy(MARGEN, pdf.h - 12)
        pdf.set_font(FUENTE, "", 8)
        pdf.set_text_color(*GRIS)
        pdf.cell(pdf.epw / 2, 5, "Cine Paradiso - Backoffice")
        pdf.cell(pdf.epw / 2, 5, _texto(f"Página {pagina} de {total}"), align="R")


def generar_reporte_ventas(datos):
    """Devuelve los bytes del PDF.

    datos: {"desde", "hasta" (YYYY-MM-DD), "local" (nombre o "Todos los locales"), "generado" (datetime),
            "resumen", "ventas_genero", "franjas_horarias", "ocupacion" ({"por_pelicula", "por_funcion"}),
            "cancelaciones" ({"por_pelicula", ...})} con el formato de las respuestas de /api/admin/dashboards.
    """
    pdf = FPDF(format="A4")
    pdf.set_title("Reporte de ventas - Cine Paradiso")
    pdf.set_author("Cine Paradiso")
    pdf.set_margins(MARGEN, MARGEN, MARGEN)
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_page()

    _encabezado(pdf, datos)
    _tarjetas_resumen(pdf, datos["resumen"])
    _seccion(pdf, "Ventas por género", "Cada venta se cuenta en el género principal de la película.", (
        ("Género", "genero", 4, "LEFT", _texto_tal_cual),
        ("Entradas", "entradas", 2, "RIGHT", numero),
        ("Participación", "porcentaje", 2, "RIGHT", _porcentaje),
        ("Monto", "monto", 2, "RIGHT", precio),
    ), datos["ventas_genero"])
    _seccion(pdf, "Entradas por franja horaria", "Franjas de dos horas según el horario de la función.", (
        ("Franja", "etiqueta", 4, "LEFT", _texto_tal_cual),
        ("Entradas", "entradas", 2, "RIGHT", numero),
        ("Participación", "porcentaje", 2, "RIGHT", _porcentaje),
    ), sorted(datos["franjas_horarias"], key=lambda fila: fila["hora_desde"]))
    _seccion(pdf, "Ocupación por película", "Butacas vendidas sobre la capacidad de sus funciones.", (
        ("Película", "pelicula", 5, "LEFT", _texto_tal_cual),
        ("Vendidas", "vendidas", 2, "RIGHT", numero),
        ("Capacidad", "capacidad", 2, "RIGHT", numero),
        ("Ocupación", "ocupacion", 2, "RIGHT", _porcentaje),
    ), datos["ocupacion"].get("por_pelicula", []))
    _seccion(pdf, "Ocupación por función", "Todas las funciones del período, de mayor a menor ocupación.", (
        ("Película", "pelicula", 5, "LEFT", _texto_tal_cual),
        ("Local", "local", 3, "LEFT", _texto_tal_cual),
        ("Sala", "sala", 2, "LEFT", _texto_tal_cual),
        ("Función", "fecha_hora", 3, "LEFT", fecha_hora),
        ("Vendidas", "vendidas", 2, "RIGHT", numero),
        ("Ocupación", "ocupacion", 2, "RIGHT", _porcentaje),
    ), datos["ocupacion"].get("por_funcion", []))
    _seccion(pdf, "Cancelaciones por película", "Compras canceladas sobre las confirmadas y canceladas.", (
        ("Película", "pelicula", 5, "LEFT", _texto_tal_cual),
        ("Compras", "compras", 2, "RIGHT", numero),
        ("Canceladas", "canceladas", 2, "RIGHT", numero),
        ("Porcentaje", "porcentaje", 2, "RIGHT", _porcentaje),
    ), datos["cancelaciones"].get("por_pelicula", []))

    _pie_de_paginas(pdf)
    return bytes(pdf.output())
