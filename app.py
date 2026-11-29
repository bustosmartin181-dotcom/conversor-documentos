"""Conversor de Documentos - interfaz grafica (Tkinter)."""
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import pymupdf
import convertidor as cv

NOMBRE_APP = "Conversor de Documentos"
TIPOS_ENTRADA = [("Documentos", "*.pdf *.docx *.txt"), ("PDF", "*.pdf"),
                 ("Word", "*.docx"), ("Texto", "*.txt")]
NOMBRES_FORMATO = {".pdf": "PDF (.pdf)", ".docx": "Word (.docx)", ".txt": "Texto (.txt)"}


def en_segundo_plano(raiz, tarea, al_terminar, al_fallar):
    """Ejecuta 'tarea' sin congelar la ventana."""
    def correr():
        try:
            res = tarea()
            raiz.after(0, lambda: al_terminar(res))
        except Exception as e:  # noqa: BLE001
            raiz.after(0, lambda: al_fallar(e))
    threading.Thread(target=correr, daemon=True).start()


# ====================================================================== VISOR
class PestanaVisor(ttk.Frame):
    def __init__(self, padre, raiz):
        super().__init__(padre, padding=6)
        self.raiz = raiz
        self.doc = None
        self.pagina = 0
        self.zoom = 1.2
        self.imagen = None

        barra = ttk.Frame(self)
        barra.pack(fill="x")
        ttk.Button(barra, text="📂 Abrir PDF", command=self.elegir).pack(side="left")
        ttk.Button(barra, text="◀", width=3, command=lambda: self.ir(-1)).pack(side="left", padx=(12, 2))
        self.lbl = ttk.Label(barra, text="Sin archivo")
        self.lbl.pack(side="left", padx=4)
        ttk.Button(barra, text="▶", width=3, command=lambda: self.ir(1)).pack(side="left", padx=2)
        ttk.Button(barra, text="➖", width=3, command=lambda: self.cambiar_zoom(-0.2)).pack(side="left", padx=(12, 2))
        ttk.Button(barra, text="➕", width=3, command=lambda: self.cambiar_zoom(0.2)).pack(side="left")

        marco = ttk.Frame(self)
        marco.pack(fill="both", expand=True, pady=(6, 0))
        self.lienzo = tk.Canvas(marco, bg="#606060", highlightthickness=0)
        sy = ttk.Scrollbar(marco, orient="vertical", command=self.lienzo.yview)
        sx = ttk.Scrollbar(marco, orient="horizontal", command=self.lienzo.xview)
        self.lienzo.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        self.lienzo.pack(fill="both", expand=True)
        self.lienzo.bind("<MouseWheel>", self.rueda)
        self.lienzo.bind("<Button-4>", lambda e: self.lienzo.yview_scroll(-3, "units"))
        self.lienzo.bind("<Button-5>", lambda e: self.lienzo.yview_scroll(3, "units"))
        for tecla, paso in (("<Prior>", -1), ("<Next>", 1)):
            raiz.bind(tecla, lambda e, p=paso: self.ir(p))

    def elegir(self):
        ruta = filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")])
        if ruta:
            self.abrir(ruta)

    def abrir(self, ruta):
        try:
            nuevo = pymupdf.open(ruta)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(NOMBRE_APP, f"No pude abrir el PDF:\n{e}")
            return
        if self.doc:
            self.doc.close()
        self.doc, self.pagina = nuevo, 0
        self.raiz.title(f"{NOMBRE_APP} - {os.path.basename(ruta)}")
        self.mostrar()

    def mostrar(self):
        if not self.doc:
            return
        png = cv.renderizar_pagina(self.doc, self.pagina, self.zoom)
        self.imagen = tk.PhotoImage(data=png)
        self.lienzo.delete("all")
        self.lienzo.create_image(10, 10, anchor="nw", image=self.imagen)
        self.lienzo.configure(scrollregion=(0, 0, self.imagen.width() + 20, self.imagen.height() + 20))
        self.lienzo.yview_moveto(0)
        self.lbl.config(text=f"Página {self.pagina + 1} de {self.doc.page_count}")

    def ir(self, paso):
        if self.doc and 0 <= self.pagina + paso < self.doc.page_count:
            self.pagina += paso
            self.mostrar()

    def cambiar_zoom(self, delta):
        self.zoom = min(4.0, max(0.4, self.zoom + delta))
        self.mostrar()

    def rueda(self, evento):
        self.lienzo.yview_scroll(int(-evento.delta / 40), "units")


# ================================================================= CONVERTIR
class PestanaConvertir(ttk.Frame):
    def __init__(self, padre, raiz):
        super().__init__(padre, padding=16)
        self.raiz = raiz
        self.origen = tk.StringVar()
        self.formato = tk.StringVar()

        ttk.Label(self, text="1. Elegí el archivo (PDF, Word o texto):").pack(anchor="w")
        fila = ttk.Frame(self)
        fila.pack(fill="x", pady=4)
        ttk.Entry(fila, textvariable=self.origen, state="readonly").pack(side="left", fill="x", expand=True)
        ttk.Button(fila, text="Buscar...", command=self.elegir).pack(side="left", padx=4)

        ttk.Label(self, text="2. ¿A qué formato lo querés pasar?").pack(anchor="w", pady=(12, 0))
        self.combo = ttk.Combobox(self, textvariable=self.formato, state="readonly", width=25)
        self.combo.pack(anchor="w", pady=4)

        self.boton = ttk.Button(self, text="3. Convertir", command=self.convertir)
        self.boton.pack(anchor="w", pady=(12, 4))
        self.progreso = ttk.Progressbar(self, mode="indeterminate")
        self.estado = ttk.Label(self, text="", foreground="#1a6")
        self.estado.pack(anchor="w", pady=4)

        lo = cv.buscar_libreoffice()
        aviso = ("✔ LibreOffice detectado: Word → PDF va a salir con muy buena calidad."
                 if lo else
                 "ℹ Word → PDF usa conversión propia. Si instalás LibreOffice (gratis), sale mejor.")
        ttk.Label(self, text=aviso, foreground="#555", wraplength=520).pack(anchor="w", side="bottom")

    def elegir(self):
        ruta = filedialog.askopenfilename(filetypes=TIPOS_ENTRADA)
        if not ruta:
            return
        opciones = cv.destinos_posibles(ruta)
        if not opciones:
            messagebox.showwarning(NOMBRE_APP, "Ese tipo de archivo no lo puedo convertir.\n"
                                   "Usá PDF, Word (.docx) o texto (.txt).")
            return
        self.origen.set(ruta)
        self.combo["values"] = [NOMBRES_FORMATO[o] for o in opciones]
        self.combo.current(0)
        self.estado.config(text="")

    def convertir(self):
        origen = self.origen.get()
        if not origen:
            messagebox.showinfo(NOMBRE_APP, "Primero elegí un archivo.")
            return
        ext = next(k for k, v in NOMBRES_FORMATO.items() if v == self.formato.get())
        base = os.path.splitext(os.path.basename(origen))[0]
        destino = filedialog.asksaveasfilename(
            initialdir=os.path.dirname(origen), initialfile=base + ext,
            defaultextension=ext, filetypes=[(NOMBRES_FORMATO[ext], "*" + ext)])
        if not destino:
            return
        self.boton.state(["disabled"])
        self.progreso.pack(fill="x", pady=4, before=self.estado)
        self.progreso.start(12)
        self.estado.config(text="Convirtiendo, aguantá un toque...", foreground="#555")

        def listo(_):
            self.terminar()
            self.estado.config(text=f"✔ Listo: {destino}", foreground="#1a6")
            if messagebox.askyesno(NOMBRE_APP, "¡Conversión terminada!\n¿Querés abrir el archivo?"):
                abrir_con_sistema(destino)

        def error(e):
            self.terminar()
            self.estado.config(text="✖ Hubo un error", foreground="#c33")
            messagebox.showerror(NOMBRE_APP, f"No se pudo convertir:\n{e}")

        en_segundo_plano(self.raiz, lambda: cv.convertir(origen, destino), listo, error)

    def terminar(self):
        self.progreso.stop()
        self.progreso.pack_forget()
        self.boton.state(["!disabled"])


# ======================================================================= UNIR
class PestanaUnir(ttk.Frame):
    def __init__(self, padre, raiz):
        super().__init__(padre, padding=16)
        self.raiz = raiz
        ttk.Label(self, text="Agregá los PDF en el orden en que los querés unir:").pack(anchor="w")
        cuerpo = ttk.Frame(self)
        cuerpo.pack(fill="both", expand=True, pady=6)
        self.lista = tk.Listbox(cuerpo, height=12, selectmode="browse")
        self.lista.pack(side="left", fill="both", expand=True)
        botones = ttk.Frame(cuerpo)
        botones.pack(side="left", fill="y", padx=6)
        for texto, accion in (("➕ Agregar", self.agregar), ("⬆ Subir", lambda: self.mover(-1)),
                              ("⬇ Bajar", lambda: self.mover(1)), ("✖ Quitar", self.quitar)):
            ttk.Button(botones, text=texto, command=accion).pack(fill="x", pady=2)
        ttk.Button(self, text="Unir PDF", command=self.unir).pack(anchor="w")

    def agregar(self):
        for r in filedialog.askopenfilenames(filetypes=[("PDF", "*.pdf")]):
            self.lista.insert("end", r)

    def mover(self, paso):
        sel = self.lista.curselection()
        if not sel:
            return
        i, j = sel[0], sel[0] + paso
        if 0 <= j < self.lista.size():
            item = self.lista.get(i)
            self.lista.delete(i)
            self.lista.insert(j, item)
            self.lista.selection_set(j)

    def quitar(self):
        for i in reversed(self.lista.curselection()):
            self.lista.delete(i)

    def unir(self):
        rutas = list(self.lista.get(0, "end"))
        if len(rutas) < 2:
            messagebox.showinfo(NOMBRE_APP, "Agregá al menos 2 PDF.")
            return
        destino = filedialog.asksaveasfilename(defaultextension=".pdf", initialfile="unido.pdf",
                                               filetypes=[("PDF", "*.pdf")])
        if destino:
            en_segundo_plano(self.raiz, lambda: cv.unir_pdfs(rutas, destino),
                             lambda _: messagebox.showinfo(NOMBRE_APP, f"✔ PDF unido:\n{destino}"),
                             lambda e: messagebox.showerror(NOMBRE_APP, f"Error al unir:\n{e}"))


# ==================================================================== DIVIDIR
class PestanaDividir(ttk.Frame):
    def __init__(self, padre, raiz):
        super().__init__(padre, padding=16)
        self.raiz = raiz
        self.origen = tk.StringVar()
        self.modo = tk.StringVar(value="rango")
        self.rango = tk.StringVar(value="1-3")

        ttk.Label(self, text="1. Elegí el PDF:").pack(anchor="w")
        fila = ttk.Frame(self)
        fila.pack(fill="x", pady=4)
        ttk.Entry(fila, textvariable=self.origen, state="readonly").pack(side="left", fill="x", expand=True)
        ttk.Button(fila, text="Buscar...", command=self.elegir).pack(side="left", padx=4)
        self.info = ttk.Label(self, text="")
        self.info.pack(anchor="w")

        ttk.Label(self, text="2. ¿Qué querés hacer?").pack(anchor="w", pady=(12, 0))
        f = ttk.Frame(self)
        f.pack(anchor="w", pady=4)
        ttk.Radiobutton(f, text="Sacar algunas páginas a un PDF nuevo. Páginas:",
                        variable=self.modo, value="rango").pack(side="left")
        ttk.Entry(f, textvariable=self.rango, width=14).pack(side="left", padx=4)
        ttk.Label(self, text="     (ejemplo: 1-3, 5, 8-10)", foreground="#777").pack(anchor="w")
        ttk.Radiobutton(self, text="Separar cada página en un PDF distinto",
                        variable=self.modo, value="todas").pack(anchor="w", pady=4)
        ttk.Button(self, text="3. Dividir", command=self.dividir).pack(anchor="w", pady=(12, 0))

    def elegir(self):
        ruta = filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")])
        if ruta:
            self.origen.set(ruta)
            with pymupdf.open(ruta) as d:
                self.info.config(text=f"Tiene {d.page_count} páginas")

    def dividir(self):
        origen = self.origen.get()
        if not origen:
            messagebox.showinfo(NOMBRE_APP, "Primero elegí un PDF.")
            return
        fallo = lambda e: messagebox.showerror(NOMBRE_APP, f"Error:\n{e}")  # noqa: E731
        if self.modo.get() == "todas":
            carpeta = filedialog.askdirectory(title="¿En qué carpeta guardo las páginas?")
            if carpeta:
                en_segundo_plano(self.raiz, lambda: cv.dividir_por_pagina(origen, carpeta),
                                 lambda r: messagebox.showinfo(NOMBRE_APP, f"✔ Se crearon {len(r)} archivos en:\n{carpeta}"),
                                 fallo)
        else:
            base = os.path.splitext(os.path.basename(origen))[0]
            destino = filedialog.asksaveasfilename(defaultextension=".pdf",
                                                   initialfile=f"{base}_extracto.pdf",
                                                   filetypes=[("PDF", "*.pdf")])
            if destino:
                rango = self.rango.get()
                en_segundo_plano(self.raiz, lambda: cv.extraer_paginas(origen, rango, destino),
                                 lambda _: messagebox.showinfo(NOMBRE_APP, f"✔ Listo:\n{destino}"),
                                 fallo)


# ===================================================================== GENERAL
def abrir_con_sistema(ruta):
    try:
        if sys.platform.startswith("win"):
            os.startfile(ruta)  # noqa: S606
        elif sys.platform == "darwin":
            os.system(f'open "{ruta}"')
        else:
            os.system(f'xdg-open "{ruta}"')
    except Exception:  # noqa: BLE001
        pass


def main():
    raiz = tk.Tk()
    raiz.title(NOMBRE_APP)
    raiz.geometry("900x700")
    raiz.minsize(640, 480)
    try:
        ttk.Style().theme_use("vista" if sys.platform.startswith("win") else "clam")
    except tk.TclError:
        pass
    pestanas = ttk.Notebook(raiz)
    pestanas.pack(fill="both", expand=True, padx=6, pady=6)
    visor = PestanaVisor(pestanas, raiz)
    pestanas.add(visor, text="  📄 Ver PDF  ")
    pestanas.add(PestanaConvertir(pestanas, raiz), text="  🔄 Convertir  ")
    pestanas.add(PestanaUnir(pestanas, raiz), text="  ➕ Unir PDF  ")
    pestanas.add(PestanaDividir(pestanas, raiz), text="  ✂ Dividir PDF  ")
    # Si se abre con doble clic en un PDF, lo muestra directo
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith(".pdf") and os.path.exists(sys.argv[1]):
        raiz.after(100, lambda: visor.abrir(sys.argv[1]))
    if "--prueba" in sys.argv:  # usado por el test automatico del build
        raiz.after(1500, raiz.destroy)
    raiz.mainloop()


if __name__ == "__main__":
    main()
