"""Punto de entrada del frontend (sitio del cliente y backoffice).

Ejecutar: flask --app src.frontend.app run --port 5001 --debug
"""
from flask import Flask, render_template

from src.frontend.config import cargar_configuracion
from src.frontend.filtros import registrar_filtros
from src.frontend.header import registrar_header
from src.frontend.routes import registrar_rutas


# Páginas de error del sitio: un solo template (errores/error.html) con el texto de cada código.
PAGINAS_DE_ERROR = {
    403: {
        "etiqueta": "Acceso restringido",
        "titulo": "No tenés permiso para ver esta página",
        "mensaje": "Esta sección es solo para administradores. Si creés que es un error, ingresá con otra cuenta.",
    },
    404: {
        "etiqueta": "Fuera de cartel",
        "titulo": "No encontramos esa página",
        "mensaje": "La película que buscabas ya no está en cartel o el link está mal escrito. "
                   "Volvé a la cartelera para elegir una función.",
    },
    405: {
        "etiqueta": "Toma equivocada",
        "titulo": "Esa acción no está disponible acá",
        "mensaje": "Llegaste a esta página de una forma que no esperábamos. Volvé a la cartelera y probá de nuevo.",
    },
    500: {
        "etiqueta": "Se cortó la cinta",
        "titulo": "Algo salió mal de nuestro lado",
        "mensaje": "Estamos rebobinando. Probá de nuevo en unos minutos; si el problema sigue, avisanos.",
    },
}


def _registrar_paginas_de_error(app):
    def mostrar_error(error):
        codigo = error.code if error.code in PAGINAS_DE_ERROR else 500
        return render_template("errores/error.html", error={"codigo": codigo, **PAGINAS_DE_ERROR[codigo]}), codigo

    for codigo in PAGINAS_DE_ERROR:
        app.register_error_handler(codigo, mostrar_error)


def create_app():
    app = Flask(__name__)
    app.config.update(cargar_configuracion())
    registrar_filtros(app)
    registrar_header(app)
    registrar_rutas(app)
    _registrar_paginas_de_error(app)
    return app
