"""Monta o .zip de entrega exigido pela Situação de Aprendizagem."""
import secrets
import shutil
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SISTEMA = RAIZ / "sistema"
IGNORAR_PASTAS = {"__pycache__", "staticfiles", ".venv", "venv", ".git"}

capturas = Path(sys.argv[1])
evidencias = RAIZ / "evidencias"
evidencias.mkdir(exist_ok=True)
for imagem in capturas.glob("*.png"):
    shutil.copy2(imagem, evidencias / imagem.name)

env = SISTEMA / ".env"
if not env.exists():
    texto = (SISTEMA / ".env.example").read_text(encoding="utf-8")
    texto = texto.replace("troque-esta-senha", secrets.token_urlsafe(24))
    texto = texto.replace("troque-por-uma-chave-longa-e-aleatoria", secrets.token_urlsafe(50))
    env.write_text(texto, encoding="utf-8", newline="\n")

destino = RAIZ / "SA_Sabor_e_Cia.zip"
with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as pacote:
    for pasta in ("modelagem", "evidencias", "sistema"):
        for arquivo in sorted((RAIZ / pasta).rglob("*")):
            relativo = arquivo.relative_to(RAIZ)
            if not arquivo.is_file() or IGNORAR_PASTAS & set(relativo.parts):
                continue
            if relativo.parts[:2] == ("sistema", "media") and arquivo.name != ".gitkeep":
                continue
            pacote.write(arquivo, relativo.as_posix())
    print("arquivos:", len(pacote.namelist()))
print("tamanho (KB):", destino.stat().st_size // 1024)
