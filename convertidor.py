"""Funciones de conversion de documentos (sin interfaz grafica).

Todo es de codigo abierto: PyMuPDF, pdf2docx, python-docx y mammoth.
"""
import html
import os
import re
import shutil
import subprocess
import tempfile

import pymupdf
import docx
import mammoth
from pdf2docx import Converter

CSS_BASE = """
body { font-family: sans-serif; font-size: 11pt; line-height: 1.35; }
h1 { font-size: 20pt; } h2 { font-size: 16pt; } h3 { font-size: 13pt; }
table { border-collapse: collapse; width: 100%; }
td, th { border: 1px solid #888; padding: 3px; }
img { max-width: 100%; }
"""
MARGEN = 56  # puntos (unos 2 cm)


# ---------------------------------------------------------------- utilidades
def leer_txt(ruta):
    """Lee un .txt probando UTF-8 y despues la codificacion clasica de Windows."""
    with open(ruta, "rb") as f:
        datos = f.read()
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return datos.decode(cod)
        except UnicodeDecodeError:
            continue
    return datos.decode("utf-8", errors="replace")


def _html_a_pdf(cuerpo_html, destino, carpeta_imagenes=None):
    archivo = pymupdf.Archive(carpeta_imagenes) if carpeta_imagenes else None
    story = pymupdf.Story(html=cuerpo_html, user_css=CSS_BASE, archive=archivo)
    pagina = pymupdf.paper_rect("a4")
    zona = pagina + (MARGEN, MARGEN, -MARGEN, -MARGEN)
    escritor = pymupdf.DocumentWriter(destino)
    seguir = True
    while seguir:
        dispositivo = escritor.begin_page(pagina)
        seguir, _ = story.place(zona)
        story.draw(dispositivo)
        escritor.end_page()
    escritor.close()


def buscar_libreoffice():
    """Devuelve la ruta de LibreOffice si esta instalado, o None."""
    for nombre in ("soffice", "libreoffice"):
        ruta = shutil.which(nombre)
        if ruta:
            return ruta
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        ruta = os.path.join(base, "LibreOffice", "program", "soffice.exe")
        if os.path.exists(ruta):
            return ruta
    return None


# --------------------------------------------------------------- conversiones
def pdf_a_word(origen, destino):
    conv = Converter(origen)
    try:
        conv.convert(destino)
    finally:
        conv.close()


def word_a_pdf(origen, destino, usar_libreoffice=True):
    """Usa LibreOffice si esta instalado (mejor calidad); si no, conversion propia."""
    soffice = buscar_libreoffice() if usar_libreoffice else None
    if soffice:
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([soffice, "--headless", "--convert-to", "pdf",
                                "--outdir", tmp, origen],
                               capture_output=True, timeout=180)
            generado = os.path.join(
                tmp, os.path.splitext(os.path.basename(origen))[0] + ".pdf")
            if r.returncode == 0 and os.path.exists(generado):
                shutil.move(generado, destino)
                return "LibreOffice"
    # Conversion propia: Word -> HTML (mammoth) -> PDF (PyMuPDF)
    with tempfile.TemporaryDirectory() as carpeta:
        contador = [0]

        def guardar_imagen(imagen):
            contador[0] += 1
            ext = imagen.content_type.split("/")[-1].replace("jpeg", "jpg")
            nombre = f"img{contador[0]}.{ext}"
            with imagen.open() as fuente, open(os.path.join(carpeta, nombre), "wb") as f:
                f.write(fuente.read())
            return {"src": nombre}

        with open(origen, "rb") as f:
            resultado = mammoth.convert_to_html(
                f, convert_image=mammoth.images.img_element(guardar_imagen))
        _html_a_pdf(resultado.value or "<p></p>", destino, carpeta)
    return "interna"


def pdf_a_txt(origen, destino):
    with pymupdf.open(origen) as doc:
        texto = "\n\n".join(p.get_text() for p in doc)
    with open(destino, "w", encoding="utf-8") as f:
        f.write(texto)


def txt_a_pdf(origen, destino):
    texto = leer_txt(origen)
    parrafos = "".join(
        f"<p>{html.escape(linea) if linea.strip() else '&nbsp;'}</p>"
        for linea in texto.splitlines()) or "<p></p>"
    _html_a_pdf(parrafos, destino)


def txt_a_word(origen, destino):
    documento = docx.Document()
    for linea in leer_txt(origen).splitlines():
        documento.add_paragraph(linea)
    documento.save(destino)


def word_a_txt(origen, destino):
    documento = docx.Document(origen)
    partes = [p.text for p in documento.paragraphs]
    for tabla in documento.tables:
        for fila in tabla.rows:
            partes.append("\t".join(c.text for c in fila.cells))
    with open(destino, "w", encoding="utf-8") as f:
        f.write("\n".join(partes))


# ------------------------------------------------------------- unir / dividir
def unir_pdfs(lista, destino):
    salida = pymupdf.open()
    for ruta in lista:
        with pymupdf.open(ruta) as d:
            salida.insert_pdf(d)
    salida.save(destino)
    salida.close()


def interpretar_rango(texto, total):
    """'1-3, 5' -> [0,1,2,4]. Las paginas empiezan en 1 para el usuario."""
    paginas = []
    for parte in re.split(r"[,;]", texto):
        parte = parte.strip()
        if not parte:
            continue
        if "-" in parte:
            a, b = (int(x) for x in parte.split("-", 1))
        else:
            a = b = int(parte)
        if a < 1 or b > total or a > b:
            raise ValueError(f"Rango invalido: {parte} (el PDF tiene {total} paginas)")
        paginas.extend(range(a - 1, b))
    if not paginas:
        raise ValueError("No indicaste ninguna pagina")
    return paginas


def extraer_paginas(origen, rango, destino):
    with pymupdf.open(origen) as doc:
        paginas = interpretar_rango(rango, doc.page_count)
        salida = pymupdf.open()
        for n in paginas:
            salida.insert_pdf(doc, from_page=n, to_page=n)
        salida.save(destino)
        salida.close()


def dividir_por_pagina(origen, carpeta):
    base = os.path.splitext(os.path.basename(origen))[0]
    creados = []
    with pymupdf.open(origen) as doc:
        for n in range(doc.page_count):
            salida = pymupdf.open()
            salida.insert_pdf(doc, from_page=n, to_page=n)
            ruta = os.path.join(carpeta, f"{base}_pag{n + 1}.pdf")
            salida.save(ruta)
            salida.close()
            creados.append(ruta)
    return creados


# ---------------------------------------------------------------------- visor
def renderizar_pagina(doc, numero, zoom=1.0):
    """Devuelve la pagina como PNG (bytes) para mostrarla en pantalla."""
    pix = doc[numero].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
    return pix.tobytes("png")


# Tabla de conversiones disponibles: (extension origen, extension destino) -> funcion
CONVERSIONES = {
    (".pdf", ".docx"): pdf_a_word,
    (".pdf", ".txt"): pdf_a_txt,
    (".docx", ".pdf"): word_a_pdf,
    (".docx", ".txt"): word_a_txt,
    (".txt", ".pdf"): txt_a_pdf,
    (".txt", ".docx"): txt_a_word,
}


def destinos_posibles(ruta):
    ext = os.path.splitext(ruta)[1].lower()
    return [d for (o, d) in CONVERSIONES if o == ext]


def convertir(origen, destino):
    o = os.path.splitext(origen)[1].lower()
    d = os.path.splitext(destino)[1].lower()
    if (o, d) not in CONVERSIONES:
        raise ValueError(f"No se puede convertir de {o} a {d}")
    return CONVERSIONES[(o, d)](origen, destino)
