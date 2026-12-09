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
        return {"status":"ok","modulo":"PCM","versao":"0.4.1"}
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


# CPS: conexao separada e transacao somente leitura.
CPS_CONFIG=BASE / "cps_config.local.json"
def cps_connect(cfg=None):
    cfg=cfg if cfg is not None else json.loads(CPS_CONFIG.read_text(encoding="utf-8"))
    if not cfg.get("dbname") or cfg["dbname"].lower()=="pstec_pcm":
        raise RuntimeError("Informe o banco original do CPS")
    return psycopg.connect(**cfg,row_factory=dict_row,connect_timeout=5,
                           options="-c default_transaction_read_only=on -c statement_timeout=20000")

def read_cps_machines(cfg=None):
    with cps_connect(cfg) as db:
        return db.execute((BASE/"cps_maquinas.sql").read_text(encoding="utf-8")).fetchall()

def setup_cps():
    default=config()
    cfg={"host":input("Servidor CPS ["+default["host"]+"]: ").strip() or default["host"],
         "port":int(input("Porta CPS ["+str(default["port"])+"]: ").strip() or default["port"]),
         "dbname":input("Nome EXATO do banco original CPS: ").strip(),
         "user":input("Usuario PostgreSQL CPS ["+default["user"]+"]: ").strip() or default["user"],
         "password":getpass.getpass("Senha PostgreSQL CPS: ")}
    rows=read_cps_machines(cfg)
    with CPS_CONFIG.open("w",encoding="utf-8") as f:
        json.dump(cfg,f,indent=2)
    print("CPS conectado em modo somente leitura. Maquinas encontradas:",len(rows))
    print("Configuracao local: nao enviar ao GitHub.")

class SetorBody(BaseModel):
    nome: str = Field(min_length=1,max_length=150)
    ativo: bool = True

@router.get("/setores")
def setores(user=Depends(authenticated)):
    with connect() as db:
        return db.execute("SELECT id,nome,ativo FROM pcm.setor WHERE ativo OR %s ORDER BY nome",(user["perfil"]=="GESTOR",)).fetchall()

def save_setor(body, setor_id=None):
    nome=body.nome.strip()
    if not nome:
        raise HTTPException(422,"Nome do setor obrigatorio")
    with connect() as db:
        db.execute("LOCK TABLE pcm.setor IN SHARE ROW EXCLUSIVE MODE")
        if db.execute("SELECT 1 FROM pcm.setor WHERE lower(trim(nome))=lower(%s) AND (%s::bigint IS NULL OR id<>%s::bigint)",(nome,setor_id,setor_id)).fetchone():
            raise HTTPException(409,"Setor ja cadastrado")
        if setor_id is None:
            return db.execute("INSERT INTO pcm.setor(nome,ativo) VALUES (%s,%s) RETURNING id,nome,ativo",(nome,body.ativo)).fetchone()
        row=db.execute("UPDATE pcm.setor SET nome=%s,ativo=%s WHERE id=%s RETURNING id,nome,ativo",(nome,body.ativo,setor_id)).fetchone()
        if not row:
            raise HTTPException(404,"Setor nao encontrado")
        return row

@router.post("/setores",status_code=201)
def novo_setor(body:SetorBody,user=Depends(gestor)):
    return save_setor(body)

@router.put("/setores/{setor_id}")
def editar_setor(setor_id:int,body:SetorBody,user=Depends(gestor)):
    return save_setor(body,setor_id)

class EquipamentoBody(BaseModel):
    nome: str = Field(min_length=1,max_length=200)
    tag: str | None = Field(default=None,max_length=100)
    setor_id: int | None = None
    localizacao: str | None = Field(default=None,max_length=200)
    fabricante: str | None = Field(default=None,max_length=150)
    modelo: str | None = Field(default=None,max_length=150)
    numero_serie: str | None = Field(default=None,max_length=150)
    criticidade: Literal["BAIXA","MEDIA","ALTA","CRITICA"] | None = None
    ativo: bool = True

@router.get("/equipamentos")
def equipamentos(user=Depends(authenticated)):
    with connect() as db:
        return db.execute("""
            SELECT e.id,e.origem,e.cps_codigo,e.nome,e.tag,e.setor_id,
                   e.localizacao,e.fabricante,e.modelo,e.numero_serie,e.criticidade,e.ativo,
                   s.nome AS setor
            FROM pcm.equipamento e LEFT JOIN pcm.setor s ON s.id=e.setor_id
            WHERE e.ativo OR %s ORDER BY e.nome,e.id
        """,(user["perfil"]=="GESTOR",)).fetchall()

def save_equipamento(body,equipamento_id=None):
    nome=body.nome.strip()
    if not nome:
        raise HTTPException(422,"Nome obrigatorio")
    vals=tuple((v.strip() or None) if isinstance(v,str) else v for v in
               (body.tag,body.setor_id,body.localizacao,body.fabricante,body.modelo,body.numero_serie,body.criticidade))
    with connect() as db:
        if body.setor_id is not None and not db.execute("SELECT 1 FROM pcm.setor WHERE id=%s",(body.setor_id,)).fetchone():
            raise HTTPException(422,"Setor inexistente")
        if equipamento_id is None:
            return db.execute("""
                INSERT INTO pcm.equipamento(origem,nome,tag,setor_id,localizacao,fabricante,modelo,numero_serie,criticidade,ativo)
                VALUES ('PCM',%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
            """,(nome,*vals,body.ativo)).fetchone()
        old=db.execute("SELECT origem FROM pcm.equipamento WHERE id=%s FOR UPDATE",(equipamento_id,)).fetchone()
        if not old:
            raise HTTPException(404,"Equipamento nao encontrado")
        return db.execute("""
            UPDATE pcm.equipamento SET nome=CASE WHEN origem='PCM' THEN %s ELSE nome END,
                tag=%s,setor_id=%s,localizacao=%s,fabricante=%s,modelo=%s,numero_serie=%s,criticidade=%s,
                ativo=CASE WHEN origem='PCM' THEN %s ELSE ativo END
            WHERE id=%s RETURNING id
        """,(nome,*vals,body.ativo,equipamento_id)).fetchone()

@router.post("/equipamentos",status_code=201)
def novo_equipamento(body:EquipamentoBody,user=Depends(gestor)):
    return save_equipamento(body)

@router.put("/equipamentos/{equipamento_id}")
def editar_equipamento(equipamento_id:int,body:EquipamentoBody,user=Depends(gestor)):
    return save_equipamento(body,equipamento_id)


@router.post("/equipamentos/sincronizar")
def sincronizar_equipamentos(user=Depends(gestor)):
    if not CPS_CONFIG.exists():
        raise HTTPException(503,"Configure a conexao CPS no servidor antes de sincronizar")
    try:
        rows=read_cps_machines()
    except Exception:
        raise HTTPException(503,"Falha na leitura do cadastro TMAQUINA. Verifique a conexao CPS.")
    valid=[]
    for row in rows:
        if row["cps_empresa"] != "1" or row["cps_codigo"] is None or not row["ativo"]:
            raise HTTPException(409,"Atualize cps_maquinas.sql: somente maquinas ativas da empresa 1")
        valid.append(("1",row["cps_codigo"],str(row["nome"] or "").strip() or ("Maquina "+row["cps_codigo"]),True))
    if not valid:
        raise HTTPException(409,"Nenhuma maquina ativa retornada. Sincronizacao interrompida.")
    if len({x[1] for x in valid})!=len(valid):
        raise HTTPException(409,"Cadastro CPS retornou codigos duplicados")
    codigos=[x[1] for x in valid]
    with connect() as db:
        db.execute("LOCK TABLE pcm.equipamento IN SHARE ROW EXCLUSIVE MODE")
        # Nao remover equipamentos que ja tenham historico ou dados complementares.
        protegidos = """(
            num_nonnulls(e.tag,e.setor_id,e.localizacao,e.fabricante,e.modelo,e.numero_serie,e.criticidade)>0
            OR EXISTS(SELECT 1 FROM pcm.chamado c WHERE c.equipamento_id=e.id)
            OR EXISTS(SELECT 1 FROM pcm.ordem_servico o WHERE o.equipamento_id=e.id)
            OR EXISTS(SELECT 1 FROM pcm.checklist_modelo m WHERE m.equipamento_id=e.id)
            OR EXISTS(SELECT 1 FROM pcm.anexo a WHERE a.equipamento_id=e.id)
        )"""
        duplicados=db.execute(
            "SELECT count(*) AS total FROM pcm.equipamento e WHERE e.origem='CPS' AND e.cps_empresa<>'1' AND "+protegidos
        ).fetchone()["total"]
        if duplicados:
            raise HTTPException(409,"Existem maquinas replicadas com dados ou historico. Nenhum registro alterado; necessario revisar os vinculos antes de consolidar.")
        removidos=db.execute(
            "DELETE FROM pcm.equipamento e WHERE e.origem='CPS' AND (e.cps_empresa<>'1' OR NOT(e.cps_codigo=ANY(%s::text[]))) AND NOT "+protegidos,
            (codigos,)
        ).rowcount
        inativados=db.execute(
            "UPDATE pcm.equipamento SET ativo=false WHERE origem='CPS' AND cps_empresa='1' AND NOT(cps_codigo=ANY(%s::text[])) AND ativo",
            (codigos,)
        ).rowcount
        with db.cursor() as cur:
            cur.executemany("""
                INSERT INTO pcm.equipamento(origem,cps_empresa,cps_codigo,nome,ativo)
                VALUES ('CPS',%s,%s,%s,%s)
                ON CONFLICT (cps_empresa,cps_codigo) WHERE origem='CPS'
                DO UPDATE SET nome=excluded.nome,ativo=excluded.ativo
            """,valid)
    return {"total":len(valid),"ativos":len(valid),"inativos":0,"removidos":removidos,"inativados":inativados}


# Chamados: solicitantes acompanham os proprios; gestores e lideres veem a fila.
class ChamadoNovo(BaseModel):
    setor_id: int
    equipamento_id: int | None = None
    local_descricao: str | None = Field(default=None,max_length=300)
    descricao: str = Field(min_length=1,max_length=10000)
    equipamento_parado: bool = False
    impacto_producao: bool = False
    risco_acidente: bool = False

@router.get("/chamados")
def chamados(user=Depends(authenticated)):
    with connect() as db:
        return db.execute("""
            SELECT c.id,c.solicitante_id,u.nome AS solicitante,c.setor_id,s.nome AS setor,
                   c.equipamento_id,e.nome AS equipamento,c.local_descricao,c.descricao,
                   c.equipamento_parado,c.impacto_producao,c.risco_acidente,
                   c.status,c.motivo,c.criado_em,v.os_id,o.status AS os_status
            FROM pcm.chamado c
            JOIN pcm.usuario u ON u.id=c.solicitante_id
            JOIN pcm.setor s ON s.id=c.setor_id
            LEFT JOIN pcm.equipamento e ON e.id=c.equipamento_id
            LEFT JOIN pcm.os_chamado v ON v.chamado_id=c.id
            LEFT JOIN pcm.ordem_servico o ON o.id=v.os_id
            WHERE %s OR c.solicitante_id=%s
            ORDER BY c.criado_em DESC,c.id DESC
        """,(user["perfil"] in ("GESTOR","LIDER","TECNICO"),user["id"])).fetchall()

@router.post("/chamados",status_code=201)
def novo_chamado(body:ChamadoNovo,user=Depends(authenticated)):
    descricao=body.descricao.strip()
    local=(body.local_descricao or "").strip() or None
    if not descricao or (body.equipamento_id is None and not local):
        raise HTTPException(422,"Informe o problema e o equipamento ou local")
    with connect() as db:
        if not db.execute("SELECT 1 FROM pcm.setor WHERE id=%s AND ativo",(body.setor_id,)).fetchone():
            raise HTTPException(422,"Selecione um setor ativo")
        if body.equipamento_id is not None and not db.execute("SELECT 1 FROM pcm.equipamento WHERE id=%s AND ativo",(body.equipamento_id,)).fetchone():
            raise HTTPException(422,"Selecione um equipamento ativo")
        return db.execute("""
            INSERT INTO pcm.chamado(solicitante_id,setor_id,equipamento_id,local_descricao,descricao,
                 equipamento_parado,impacto_producao,risco_acidente)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id,status,criado_em
        """,(user["id"],body.setor_id,body.equipamento_id,local,descricao,
             body.equipamento_parado,body.impacto_producao,body.risco_acidente)).fetchone()

class ChamadoAcao(BaseModel):
    status: Literal["EM_ANALISE","REJEITADO","CANCELADO","ABERTO"]
    motivo: str | None = Field(default=None,max_length=2000)

@router.patch("/chamados/{chamado_id}")
def acao_chamado(chamado_id:int,body:ChamadoAcao,user=Depends(authenticated)):
    motivo=(body.motivo or "").strip() or None
    if body.status in ("REJEITADO","CANCELADO") and not motivo:
        raise HTTPException(422,"Informe o motivo")
    with connect() as db:
        row=db.execute("SELECT id,status,solicitante_id FROM pcm.chamado WHERE id=%s FOR UPDATE",(chamado_id,)).fetchone()
        if not row:
            raise HTTPException(404,"Chamado nao encontrado")
        gestor_atual=user["perfil"]=="GESTOR"
        if not gestor_atual:
            if row["solicitante_id"]!=user["id"]:
                raise HTTPException(404,"Chamado nao encontrado")
            if body.status!="CANCELADO" or row["status"]!="ABERTO":
                raise HTTPException(403,"Somente o gestor pode alterar esta situacao")
        transicoes={"ABERTO":{"EM_ANALISE","REJEITADO","CANCELADO"},
                    "EM_ANALISE":{"ABERTO","REJEITADO","CANCELADO"},
                    "REJEITADO":{"ABERTO"},"CANCELADO":{"ABERTO"}}
        if body.status not in transicoes.get(row["status"],set()):
            raise HTTPException(409,"Transicao de status nao permitida")
        return db.execute("UPDATE pcm.chamado SET status=%s,motivo=%s WHERE id=%s RETURNING id,status,motivo",
                          (body.status,motivo,chamado_id)).fetchone()


# Observacoes: autor e data definidos pelo servidor, sem edicao ou exclusao pela API.
class ChamadoObservacao(BaseModel):
    observacao: str = Field(min_length=1,max_length=10000)

def verifica_acesso_chamado(db,chamado_id,user):
    row=db.execute("SELECT id FROM pcm.chamado WHERE id=%s AND (solicitante_id=%s OR %s)",
                   (chamado_id,user["id"],user["perfil"] in ("GESTOR","LIDER","TECNICO"))).fetchone()
    if not row:
        raise HTTPException(404,"Chamado nao encontrado")

@router.get("/chamados/{chamado_id}/observacoes")
def observacoes_chamado(chamado_id:int,response:Response,user=Depends(authenticated)):
    response.headers["Cache-Control"]="no-store"
    with connect() as db:
        verifica_acesso_chamado(db,chamado_id,user)
        return db.execute("""
            SELECT id,usuario_id,usuario_nome,observacao,criado_em
            FROM pcm.chamado_observacao
            WHERE chamado_id=%s ORDER BY criado_em DESC,id DESC
        """,(chamado_id,)).fetchall()

@router.post("/chamados/{chamado_id}/observacoes",status_code=201)
def nova_observacao_chamado(chamado_id:int,body:ChamadoObservacao,user=Depends(authenticated)):
    obs=body.observacao.strip()
    if not obs:
        raise HTTPException(422,"Informe uma observacao")
    with connect() as db:
        verifica_acesso_chamado(db,chamado_id,user)
        return db.execute("""
            INSERT INTO pcm.chamado_observacao(chamado_id,usuario_id,usuario_nome,observacao)
            VALUES (%s,%s,%s,%s)
            RETURNING id,usuario_id,usuario_nome,observacao,criado_em
        """,(chamado_id,user["id"],user["nome"],obs)).fetchone()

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
    parser.add_argument("action",choices=["setup","change-password","setup-cps"])
    args=parser.parse_args()
    if args.action=="setup":
        setup()
    elif args.action=="setup-cps":
        setup_cps()
    else:
        change_password()
