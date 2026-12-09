"""PCM PSTEC: authentication router. Configure locally with python pcm_backend.py setup."""
import argparse
import getpass
import hashlib
import hmac
import json
import secrets
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from typing import Literal
from psycopg.errors import UniqueViolation

BASE = Path(__file__).resolve().parent
CONFIG = BASE / "pcm_config.local.json"
ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 4
router = APIRouter(prefix="/pcm", tags=["PCM"])
bearer = HTTPBearer(auto_error=False)

def config():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    if cfg.get("dbname") != "pstec_pcm":
        raise RuntimeError("Banco PCM incorreto")
    return cfg

def connect():
    return psycopg.connect(**config(), row_factory=dict_row, connect_timeout=5)

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return "$".join(("pbkdf2_sha256",str(ITERATIONS),salt,digest.hex()))

def verify_password(password, encoded):
    try:
        scheme, rounds, salt, digest = encoded.split("$")
        if scheme != "pbkdf2_sha256" or not 100_000 <= int(rounds) <= 2_000_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(actual.hex(), digest)
    except (ValueError, AttributeError):
        return False

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def authenticated(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    if not creds or len(creds.credentials) > 200:
        raise HTTPException(401, "Entre no PCM")
    with connect() as db:
        user = db.execute("""
            SELECT u.id,u.nome,u.login,u.perfil
            FROM pcm.sessao s JOIN pcm.usuario u ON u.id=s.usuario_id
            WHERE s.token_hash=%s AND s.expira_em>now() AND u.ativo
        """, (token_hash(creds.credentials),)).fetchone()
    if not user:
        raise HTTPException(401, "Sessao invalida ou expirada")
    return user

def gestor(user=Depends(authenticated)):
    if user["perfil"] != "GESTOR":
        raise HTTPException(403, "Acesso exclusivo do gestor")
    return user

class Login(BaseModel):
    login: str = Field(min_length=1, max_length=100)
    senha: str = Field(min_length=1, max_length=256)

@router.get("/health")
def health():
    try:
        with connect() as db:
            db.execute("SELECT 1 FROM pcm.sessao LIMIT 1")
        return {"status":"ok","modulo":"PCM","versao":"0.2.0"}
    except Exception:
        raise HTTPException(503, "Banco PCM indisponivel")

@router.post("/auth/login")
def login(body: Login, response: Response):
    name = body.login.strip().lower()
    key = token_hash(name)
    with connect() as db:
        db.execute("DELETE FROM pcm.login_tentativa WHERE janela_inicio < now()-interval '1 hour'")
        attempt = db.execute("""
            INSERT INTO pcm.login_tentativa(chave,tentativas) VALUES (%s,1)
            ON CONFLICT (chave) DO UPDATE SET
              tentativas=CASE WHEN pcm.login_tentativa.janela_inicio < now()-interval '15 minutes'
                 THEN 1 ELSE pcm.login_tentativa.tentativas+1 END,
              janela_inicio=CASE WHEN pcm.login_tentativa.janela_inicio < now()-interval '15 minutes'
                 THEN now() ELSE pcm.login_tentativa.janela_inicio END
            RETURNING tentativas
        """,(key,)).fetchone()
        user = db.execute("""
          SELECT id,nome,login,perfil,senha_hash,ativo
          FROM pcm.usuario WHERE lower(trim(login))=%s
        """,(name,)).fetchone()
    if attempt["tentativas"] > 8:
        raise HTTPException(429,"Muitas tentativas. Aguarde 15 minutos.")
    dummy = "$".join(("pbkdf2_sha256","600000","00"*16,"00"*32))
    valid = verify_password(body.senha, user["senha_hash"] if user else dummy)
    if not user or not user["ativo"] or not valid:
        raise HTTPException(401,"Login ou senha invalidos")
    token = secrets.token_urlsafe(48)
    with connect() as db:
        db.execute("DELETE FROM pcm.login_tentativa WHERE chave=%s",(key,))
        db.execute("DELETE FROM pcm.sessao WHERE expira_em<=now()")
        db.execute("""
            INSERT INTO pcm.sessao(token_hash,usuario_id,expira_em)
            VALUES (%s,%s,now()+interval '12 hours')
        """,(token_hash(token),user["id"]))
    response.headers["Cache-Control"]="no-store"
    return {"access_token":token,"token_type":"bearer","expires_in":43200,
            "usuario":{k:user[k] for k in ("id","nome","login","perfil")}}

@router.get("/auth/me")
def me(response: Response, user=Depends(authenticated)):
    response.headers["Cache-Control"]="no-store"
    return user

@router.post("/auth/logout")
def logout(creds: HTTPAuthorizationCredentials=Depends(bearer)):
    if creds and len(creds.credentials)<=200:
        with connect() as db:
            db.execute("DELETE FROM pcm.sessao WHERE token_hash=%s",(token_hash(creds.credentials),))
    return {"ok":True}


# Gestao independente de usuarios.
Perfil = Literal["SOLICITANTE","TECNICO","LIDER","GESTOR"]

class UsuarioNovo(BaseModel):
    nome: str = Field(min_length=1,max_length=150)
    login: str = Field(min_length=1,max_length=100)
    senha: str = Field(min_length=MIN_PASSWORD_LENGTH,max_length=256)
    perfil: Perfil

class UsuarioEdicao(BaseModel):
    nome: str = Field(min_length=1,max_length=150)
    login: str = Field(min_length=1,max_length=100)
    perfil: Perfil
    ativo: bool
    senha: str | None = Field(default=None,min_length=MIN_PASSWORD_LENGTH,max_length=256)

def normaliza_usuario(body):
    nome=body.nome.strip()
    login_name=body.login.strip().lower()
    if not nome or not login_name or any(c.isspace() for c in login_name):
        raise HTTPException(422,"Informe nome e login valido, sem espacos")
    return nome,login_name

@router.get("/usuarios")
def usuarios(response: Response, user=Depends(gestor)):
    response.headers["Cache-Control"]="no-store"
    with connect() as db:
        return db.execute("SELECT id,nome,login,perfil,ativo,criado_em FROM pcm.usuario ORDER BY nome,id").fetchall()

@router.post("/usuarios",status_code=201)
def cria_usuario(body: UsuarioNovo,user=Depends(gestor)):
    nome,login_name=normaliza_usuario(body)
    try:
        with connect() as db:
            return db.execute("""
                INSERT INTO pcm.usuario(nome,login,senha_hash,perfil)
                VALUES (%s,%s,%s,%s)
                RETURNING id,nome,login,perfil,ativo,criado_em
            """,(nome,login_name,hash_password(body.senha),body.perfil)).fetchone()
    except UniqueViolation:
        raise HTTPException(409,"Login ja cadastrado")

@router.put("/usuarios/{usuario_id}")
def edita_usuario(usuario_id: int,body: UsuarioEdicao,user=Depends(gestor)):
    nome,login_name=normaliza_usuario(body)
    try:
        with connect() as db:
            db.execute("LOCK TABLE pcm.usuario IN SHARE ROW EXCLUSIVE MODE")
            actor=db.execute("SELECT perfil,ativo FROM pcm.usuario WHERE id=%s",(user["id"],)).fetchone()
            if not actor or not actor["ativo"] or actor["perfil"]!="GESTOR":
                raise HTTPException(403,"Acesso exclusivo do gestor")
            atual=db.execute("SELECT id,login,perfil,ativo FROM pcm.usuario WHERE id=%s FOR UPDATE",(usuario_id,)).fetchone()
            if not atual:
                raise HTTPException(404,"Usuario nao encontrado")
            if usuario_id==user["id"] and (not body.ativo or body.perfil!="GESTOR"):
                raise HTTPException(409,"Nao e permitido desativar ou remover seu proprio perfil de gestor")
            if atual["ativo"] and atual["perfil"]=="GESTOR" and (not body.ativo or body.perfil!="GESTOR"):
                if not db.execute("SELECT 1 FROM pcm.usuario WHERE ativo AND perfil='GESTOR' AND id<>%s LIMIT 1",(usuario_id,)).fetchone():
                    raise HTTPException(409,"Mantenha pelo menos um gestor ativo")
            nova_senha=hash_password(body.senha) if body.senha is not None else None
            result=db.execute("""
                UPDATE pcm.usuario SET nome=%s,login=%s,perfil=%s,ativo=%s,
                    senha_hash=COALESCE(%s,senha_hash)
                WHERE id=%s RETURNING id,nome,login,perfil,ativo,criado_em
            """,(nome,login_name,body.perfil,body.ativo,nova_senha,usuario_id)).fetchone()
            if nova_senha or atual["login"]!=login_name or atual["perfil"]!=body.perfil or not body.ativo:
                db.execute("DELETE FROM pcm.sessao WHERE usuario_id=%s",(usuario_id,))
            if nova_senha:
                db.execute("DELETE FROM pcm.login_tentativa WHERE chave IN (%s,%s)",(token_hash(atual["login"].strip().lower()),token_hash(login_name)))
            return result
    except UniqueViolation:
        raise HTTPException(409,"Login ja cadastrado")

def setup():
    if CONFIG.exists():
        cfg=config()
        print("Configuracao local existente sera reutilizada.")
    else:
        cfg={"host":input("Servidor PostgreSQL [127.0.0.1]: ").strip() or "127.0.0.1",
             "port":int(input("Porta [5432]: ").strip() or "5432"),
             "dbname":"pstec_pcm",
             "user":input("Usuario PostgreSQL do PCM: ").strip(),
             "password":getpass.getpass("Senha PostgreSQL: ")}
    with psycopg.connect(**cfg, row_factory=dict_row, connect_timeout=5) as db:
        db.execute("SELECT 1 FROM pcm.sessao LIMIT 1")
        db.execute("LOCK TABLE pcm.usuario IN SHARE ROW EXCLUSIVE MODE")
        if db.execute("SELECT 1 FROM pcm.usuario WHERE perfil='GESTOR' AND ativo LIMIT 1").fetchone():
            print("Gestor ativo ja existe. Nenhuma senha foi alterada.")
        else:
            nome=input("Nome do primeiro gestor: ").strip()
            login_name=input("Login do primeiro gestor: ").strip().lower()
            if not nome or not login_name:
                raise ValueError("Nome e login obrigatorios")
            pwd=getpass.getpass(f"Senha do gestor (minimo {MIN_PASSWORD_LENGTH} caracteres): ")
            if len(pwd)<MIN_PASSWORD_LENGTH or len(pwd)>256 or pwd!=getpass.getpass("Confirme a senha: "):
                raise ValueError("Senha invalida ou confirmacao diferente")
            db.execute("INSERT INTO pcm.usuario(nome,login,senha_hash,perfil) VALUES (%s,%s,%s,'GESTOR')",
                       (nome,login_name,hash_password(pwd)))
    if not CONFIG.exists():
        with CONFIG.open("x", encoding="utf-8") as f:
            json.dump(cfg,f,indent=2)
    print("Configuracao PCM concluida. Proteja o arquivo local; nao envie ao GitHub.")

def change_password():
    login_name=input("Login do usuario PCM: ").strip().lower()
    if not login_name:
        raise ValueError("Informe o login")
    pwd=getpass.getpass(f"Nova senha (minimo {MIN_PASSWORD_LENGTH} caracteres): ")
    if not MIN_PASSWORD_LENGTH <= len(pwd) <= 256:
        raise ValueError("Tamanho de senha invalido")
    if pwd!=getpass.getpass("Confirme a nova senha: "):
        raise ValueError("Confirmacao diferente")
    with connect() as db:
        user=db.execute("UPDATE pcm.usuario SET senha_hash=%s WHERE lower(trim(login))=%s AND ativo RETURNING id",
                        (hash_password(pwd),login_name)).fetchone()
        if not user:
            raise ValueError("Usuario ativo nao encontrado")
        db.execute("DELETE FROM pcm.sessao WHERE usuario_id=%s",(user["id"],))
        db.execute("DELETE FROM pcm.login_tentativa WHERE chave=%s",(token_hash(login_name),))
    print("Senha atualizada. Sessoes anteriores encerradas.")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["setup","change-password"])
    args=parser.parse_args()
    if args.action=="setup":
        setup()
    else:
        change_password()
