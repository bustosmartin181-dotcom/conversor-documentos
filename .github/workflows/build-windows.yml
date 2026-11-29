name: Armar programa para Windows

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: write

jobs:
  build:
    runs-on: windows-latest
    steps:
      - name: Bajar el codigo
        uses: actions/checkout@v4

      - name: Instalar Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Instalar librerias
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt pytest pyinstaller

      - name: Probar conversiones (tests)
        run: python -m pytest -q tests

      - name: Armar el .exe
        run: >
          pyinstaller --noconfirm --onefile --windowed
          --name ConversorDocumentos
          --collect-all pdf2docx
          --collect-all pymupdf
          app.py

      - name: Probar que el .exe arranca
        shell: pwsh
        run: |
          $p = Start-Process -FilePath "dist\ConversorDocumentos.exe" -ArgumentList "--prueba" -PassThru
          if (-not $p.WaitForExit(90000)) { $p.Kill(); throw "El programa no respondio" }
          Write-Host "Codigo de salida: $($p.ExitCode)"
          if ($p.ExitCode -ne 0) { throw "El programa fallo al arrancar" }

      - name: Guardar el .exe como artefacto
        uses: actions/upload-artifact@v4
        with:
          name: ConversorDocumentos
          path: dist/ConversorDocumentos.exe

      - name: Publicar en Releases (para descargar facil)
        uses: softprops/action-gh-release@v2
        with:
          tag_name: v1.${{ github.run_number }}
          name: Conversor de Documentos v1.${{ github.run_number }}
          body: Descarga ConversorDocumentos.exe y abrilo con doble clic.
          files: dist/ConversorDocumentos.exe
