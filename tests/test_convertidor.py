import os
import sys

import docx
import pymupdf
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import convertidor as cv  # noqa: E402

TEXTO = "Hola Martín, año 2026: ñandú, acción ¿qué tal?"


@pytest.fixture
def pdf(tmp_path):
    ruta = tmp_path / "ejemplo.pdf"
    d = pymupdf.open()
    for i in range(5):
        p = d.new_page()
        p.insert_text((72, 72), f"Pagina {i + 1}", fontsize=14)
    d.save(ruta)
    return str(ruta)


@pytest.fixture
def word(tmp_path):
    ruta = tmp_path / "ejemplo.docx"
    d = docx.Document()
    d.add_heading("Titulo de prueba", 1)
    d.add_paragraph(TEXTO)
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text = "celda A"
    t.rows[0].cells[1].text = "celda B"
    d.save(ruta)
    return str(ruta)


@pytest.fixture
def txt(tmp_path):
    ruta = tmp_path / "ejemplo.txt"
    ruta.write_text(TEXTO + "\nSegunda linea\n\nCuarta", encoding="utf-8")
    return str(ruta)


def texto_pdf(ruta):
    with pymupdf.open(ruta) as d:
        return "".join(p.get_text() for p in d)


def test_pdf_a_word(pdf, tmp_path):
    out = str(tmp_path / "s.docx")
    cv.convertir(pdf, out)
    texto = "\n".join(p.text for p in docx.Document(out).paragraphs)
    assert "Pagina 1" in texto and "Pagina 5" in texto


def test_word_a_pdf_interno(word, tmp_path):
    out = str(tmp_path / "s.pdf")
    assert cv.word_a_pdf(word, out, usar_libreoffice=False) == "interna"
    t = texto_pdf(out)
    assert "Titulo de prueba" in t and "ñandú" in t and "celda B" in t


def test_word_a_txt(word, tmp_path):
    out = tmp_path / "s.txt"
    cv.convertir(word, str(out))
    t = out.read_text(encoding="utf-8")
    assert TEXTO in t and "celda A\tcelda B" in t


def test_txt_a_word(txt, tmp_path):
    out = str(tmp_path / "s.docx")
    cv.convertir(txt, out)
    assert docx.Document(out).paragraphs[0].text == TEXTO


def test_txt_a_pdf(txt, tmp_path):
    out = str(tmp_path / "s.pdf")
    cv.convertir(txt, out)
    t = texto_pdf(out)
    assert "acción" in t and "Cuarta" in t


def test_txt_windows_cp1252(tmp_path):
    ruta = tmp_path / "viejo.txt"
    ruta.write_bytes("Año con ñ".encode("cp1252"))
    assert cv.leer_txt(str(ruta)) == "Año con ñ"


def test_txt_largo_varias_paginas(tmp_path):
    ruta = tmp_path / "largo.txt"
    ruta.write_text("\n".join(f"Linea {i}" for i in range(300)), encoding="utf-8")
    out = str(tmp_path / "s.pdf")
    cv.txt_a_pdf(str(ruta), out)
    with pymupdf.open(out) as d:
        assert d.page_count > 1
    assert "Linea 299" in texto_pdf(out)


def test_pdf_a_txt(pdf, tmp_path):
    out = tmp_path / "s.txt"
    cv.convertir(pdf, str(out))
    assert "Pagina 3" in out.read_text(encoding="utf-8")


def test_unir(pdf, tmp_path):
    out = str(tmp_path / "u.pdf")
    cv.unir_pdfs([pdf, pdf], out)
    with pymupdf.open(out) as d:
        assert d.page_count == 10


def test_extraer_rango(pdf, tmp_path):
    out = str(tmp_path / "e.pdf")
    cv.extraer_paginas(pdf, "1-2, 5", out)
    with pymupdf.open(out) as d:
        assert d.page_count == 3
        assert "Pagina 5" in d[2].get_text()


def test_rango_invalido():
    with pytest.raises(ValueError):
        cv.interpretar_rango("4-9", 5)
    with pytest.raises(ValueError):
        cv.interpretar_rango(" ", 5)


def test_dividir(pdf, tmp_path):
    creados = cv.dividir_por_pagina(pdf, str(tmp_path))
    assert len(creados) == 5 and all(os.path.exists(c) for c in creados)


def test_renderizar(pdf):
    with pymupdf.open(pdf) as d:
        assert cv.renderizar_pagina(d, 0)[:4] == b"\x89PNG"


def test_conversion_no_soportada(pdf, tmp_path):
    with pytest.raises(ValueError):
        cv.convertir(pdf, str(tmp_path / "x.xlsx"))


def test_pdf_con_imagen_y_tabla_a_word(tmp_path):
    """Caso real: PDF con mapa/imagen y tabla -> Word editable."""
    img = tmp_path / "mapa.png"
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 120), 0)
    pix.set_rect(pix.irect, (40, 120, 200))
    pix.save(str(img))
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 60), "Mapa de la zona", fontsize=16)
    p.insert_image(pymupdf.Rect(72, 80, 372, 260), filename=str(img))
    for i, fila in enumerate([("Lugar", "Distancia"), ("Mendoza", "0 km"), ("Godoy Cruz", "5 km")]):
        y = 300 + i * 20
        for j, t in enumerate(fila):
            r = pymupdf.Rect(72 + j * 150, y, 222 + j * 150, y + 20)
            p.draw_rect(r)
            p.insert_text((r.x0 + 4, r.y1 - 6), t, fontsize=11)
    origen = str(tmp_path / "mapa.pdf")
    d.save(origen)
    out = str(tmp_path / "mapa.docx")
    cv.pdf_a_word(origen, out)
    w = docx.Document(out)
    assert len(w.inline_shapes) >= 1
    texto = "\n".join(p.text for p in w.paragraphs) + "".join(
        c.text for t in w.tables for r in t.rows for c in r.cells)
    assert "Mapa de la zona" in texto and "Godoy Cruz" in texto
