"""Register PCM router in existing PSTEC API, preserving original file."""
import ast
from datetime import datetime
from pathlib import Path
import shutil
import sys
import tempfile
import os

root = Path(r"C:\api-dados")
path = root / "api.py"
if not path.is_file():
    sys.exit("ERRO: api.py nao encontrado. Nenhuma alteracao.")
if not (root / "pcm" / "pcm_config.local.json").is_file():
    sys.exit("ERRO: configure o PCM antes de ativar.")
source = path.read_bytes()
marker = b"# BEGIN PSTEC PCM ROUTER"
if marker in source:
    if source.count(marker) != 1 or b"app.include_router(pcm_router)" not in source:
        sys.exit("ERRO: bloco PCM incompleto. Nenhuma alteracao.")
    print("Router PCM ja registrado. Nenhuma alteracao.")
    sys.exit(0)
tree = ast.parse(source, filename=str(path))
def defines_app(node):
    if isinstance(node, ast.Assign):
        return any(isinstance(t, ast.Name) and t.id == "app" for t in node.targets)
    if isinstance(node, ast.AnnAssign):
        return isinstance(node.target, ast.Name) and node.target.id == "app"
    return False
if not any(defines_app(node) for node in tree.body):
    sys.exit("ERRO: app nao localizado no nivel principal de api.py. Nenhuma alteracao.")
if b"pcm_backend" in source:
    sys.exit("ERRO: referencia PCM ja encontrada. Verificar manualmente.")
newline = b"\r\n" if b"\r\n" in source else b"\n"
block = newline.join([
    b"", b"", marker,
    b"from pcm.pcm_backend import router as pcm_router",
    b"app.include_router(pcm_router)",
    b"# END PSTEC PCM ROUTER", b""
])
candidate = source + block
compile(candidate, str(path), "exec")
backup = root / ("api.py.antes_pcm_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".bak")
shutil.copy2(path, backup)
tmp = None
try:
    with tempfile.NamedTemporaryFile(dir=root, prefix="api_pcm_", suffix=".tmp", delete=False) as f:
        tmp = Path(f.name)
        f.write(candidate)
    if path.read_bytes() != source:
        sys.exit("ERRO: api.py mudou durante a instalacao. Nenhuma alteracao.")
    os.replace(tmp, path)
finally:
    if tmp is not None and tmp.exists():
        tmp.unlink()
print("Router PCM registrado em api.py.")
print("Backup:", backup)
print("Sintaxe validada. A API ainda precisa ser reiniciada.")
