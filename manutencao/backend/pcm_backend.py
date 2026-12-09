"""PCM PSTEC: authentication router. Configure locally with python pcm_backend.py setup."""
import argparse
import getpass
import hashlib
import hmac
import json
import secrets
from pathlib import Path
from datetime import datetime, timezone, date, time, timedelta
import asyncio
import calendar
import logging
import uuid
from decimal import Decimal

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
        if user:
            user["permissoes"]=permissoes_perfil(db,user["perfil"])
    if not user:
        raise HTTPException(401, "Sessao invalida ou expirada")
    return user

def gestor(user=Depends(authenticated)):
    if user["perfil"] != "GESTOR":
        raise HTTPException(403, "Acesso exclusivo do gestor")
    return user


PERMISSOES=[["chamados_ver","Chamados","Visualizar chamados",["LIDER","TECNICO","SOLICITANTE"]],["chamados_todos","Chamados","Visualizar chamados de outros usuários",["LIDER","TECNICO"]],["chamados_criar","Chamados","Abrir chamado",["LIDER","TECNICO","SOLICITANTE"]],["chamados_triagem","Chamados","Analisar, rejeitar e reabrir chamados",["LIDER"]],["chamados_cancelar","Chamados","Cancelar chamado",["LIDER","TECNICO","SOLICITANTE"]],["chamados_observar","Chamados","Incluir observações",["LIDER","TECNICO","SOLICITANTE"]],["os_ver","Ordens de serviço","Visualizar ordens de serviço / Kanban",["LIDER","TECNICO"]],["os_todas","Ordens de serviço","Visualizar todas as OS (sem restrição de responsável)",["LIDER"]],["os_criar","Ordens de serviço","Criar OS e converter chamado",["LIDER"]],["os_vincular","Ordens de serviço","Vincular chamado a OS existente",["LIDER"]],["os_editar","Ordens de serviço","Editar OS",["LIDER"]],["os_tecnicos","Ordens de serviço","Alterar técnicos responsáveis",["LIDER"]],["os_mover","Ordens de serviço","Movimentar OS e enviar para validação",["LIDER","TECNICO"]],["os_cancelar","Ordens de serviço","Cancelar OS",["LIDER"]],["os_validar","Ordens de serviço","Validar e encerrar OS",["LIDER"]],["os_retornar_validacao","Ordens de serviço","Retornar OS da validação para execução",["LIDER"]],["os_observar","Ordens de serviço","Incluir observações internas",["LIDER","TECNICO"]],["os_compartilhar","Ordens de serviço","Compartilhar observações no chamado",["LIDER","TECNICO"]],["os_checklist_criar","Checklist","Adicionar atividades",["LIDER"]],["os_checklist_marcar","Checklist","Preencher checklist em execução",["LIDER","TECNICO"]],["calendario_ver","Calendário","Visualizar calendário",["LIDER","TECNICO"]],["os_programar","Calendário","Programar e reprogramar OS",["LIDER"]],["equip_ver","Equipamentos e setores","Visualizar cadastro de equipamentos",["LIDER"]],["equip_editar","Equipamentos e setores","Cadastrar e editar equipamentos",["LIDER"]],["equip_sync","Equipamentos e setores","Sincronizar máquinas do CPS",["LIDER"]],["setor_editar","Equipamentos e setores","Cadastrar e editar setores",["LIDER"]],["qr_imprimir","Equipamentos e setores","Gerar e imprimir etiquetas QR Code",["LIDER"]],["modelos_ver","Modelos de checklist","Visualizar modelos",["LIDER"]],["modelos_editar","Modelos de checklist","Criar e versionar modelos",["LIDER"]],["modelos_aplicar","Modelos de checklist","Aplicar modelo à OS",["LIDER"]],["preventivas_ver","Manutenção preventiva","Visualizar planos e histórico",["LIDER"]],["preventivas_editar","Manutenção preventiva","Cadastrar e editar planos",["LIDER"]],["preventivas_gerar","Manutenção preventiva","Gerar OS preventivas vencidas e próximas",["LIDER"]],["materiais_ver","Materiais e compras","Consultar produtos, estoque e necessidades da OS",["LIDER","TECNICO"]],["materiais_solicitar","Materiais e compras","Registrar necessidades de materiais e serviços",["LIDER","TECNICO"]],["materiais_aprovar","Materiais e compras","Conferir e aprovar necessidades",["LIDER"]],["os_custo_previsto_ver","Custos da manutenção","Visualizar custo previsto",["LIDER"]],["os_custo_previsto_editar","Custos da manutenção","Cadastrar e alterar custo previsto",["LIDER"]],["os_custo_realizado_ver","Custos da manutenção","Visualizar custo realizado de compras e saídas",["LIDER"]]]
PERMISSAO_IDS={p[0] for p in PERMISSOES}
PERFIS_EDITAVEIS=("LIDER","TECNICO","SOLICITANTE")

def permissoes_perfil(db,perfil):
    if perfil=="GESTOR":
        return {key:True for key in PERMISSAO_IDS}
    values={p[0]:perfil in p[3] for p in PERMISSOES}
    for row in db.execute("SELECT funcionalidade,permitido FROM pcm.perfil_permissao WHERE perfil=%s",(perfil,)).fetchall():
        if row["funcionalidade"] in values:
            values[row["funcionalidade"]]=row["permitido"]
    return values

def pode(user,key):
    return user["perfil"]=="GESTOR" or user.get("permissoes",{}).get(key,False)

def exigir(user,key):
    if not pode(user,key):
        raise HTTPException(403,"Funcionalidade nao habilitada para seu perfil")

def exigir_os(user,key):
    exigir(user,"os_ver")
    exigir(user,key)

def exigir_chamado(user,key):
    exigir(user,"chamados_ver")
    exigir(user,key)

class PermissaoBody(BaseModel):
    permissoes:dict[str,bool]

@router.get("/perfis/permissoes")
def matriz_permissoes(user=Depends(gestor)):
    with connect() as db:
        return {"funcionalidades":[{"id":p[0],"grupo":p[1],"nome":p[2]} for p in PERMISSOES],
                "perfis":{perfil:permissoes_perfil(db,perfil) for perfil in ("GESTOR",*PERFIS_EDITAVEIS)}}

@router.put("/perfis/permissoes/{perfil}")
def salvar_permissoes(perfil:str,body:PermissaoBody,user=Depends(gestor)):
    if perfil not in PERFIS_EDITAVEIS:
        raise HTTPException(403,"Permissoes do gestor sao fixas")
    if set(body.permissoes)!=PERMISSAO_IDS:
        raise HTTPException(422,"Matriz incompleta ou funcionalidades invalidas")
    with connect() as db:
        db.execute("LOCK TABLE pcm.perfil_permissao IN SHARE ROW EXCLUSIVE MODE")
        antes=permissoes_perfil(db,perfil)
        mudancas={k:{"antes":antes[k],"depois":v} for k,v in body.permissoes.items() if antes[k]!=v}
        with db.cursor() as cur:
            cur.executemany("""INSERT INTO pcm.perfil_permissao(perfil,funcionalidade,permitido)
                VALUES (%s,%s,%s) ON CONFLICT (perfil,funcionalidade) DO UPDATE SET permitido=excluded.permitido""",
                [(perfil,k,v) for k,v in body.permissoes.items()])
        if mudancas:
            db.execute("INSERT INTO pcm.perfil_permissao_historico(usuario_id,perfil,alteracoes) VALUES (%s,%s,%s::jsonb)",(user["id"],perfil,json.dumps(mudancas)))
    return {"ok":True}

class Login(BaseModel):
    login: str = Field(min_length=1, max_length=100)
    senha: str = Field(min_length=1, max_length=256)

@router.get("/health")
def health():
    try:
        with connect() as db:
            db.execute("SELECT 1 FROM pcm.sessao LIMIT 1")
        return {"status":"ok","modulo":"PCM","versao":"0.10.0"}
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
    if not any(pode(user,k) for k in ("equip_ver","chamados_criar","os_criar","os_editar","modelos_ver","modelos_editar","preventivas_ver","preventivas_editar")):
        raise HTTPException(403,"Cadastro indisponivel")
    with connect() as db:
        return db.execute("SELECT id,nome,ativo FROM pcm.setor WHERE ativo OR %s ORDER BY nome",(pode(user,"setor_editar"),)).fetchall()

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
def novo_setor(body:SetorBody,user=Depends(authenticated)):
    exigir(user,"setor_editar")
    exigir(user,"equip_ver")
    return save_setor(body)

@router.put("/setores/{setor_id}")
def editar_setor(setor_id:int,body:SetorBody,user=Depends(authenticated)):
    exigir(user,"setor_editar")
    exigir(user,"equip_ver")
    return save_setor(body,setor_id)

class EquipamentoBody(BaseModel):
    nome: str = Field(min_length=1,max_length=200)
    tag: str | None = Field(default=None,max_length=100)
    setor_id: int | None = None
    localizacao: str | None = Field(default=None,max_length=200)
    fabricante: str | None = Field(default=None,max_length=150)
    modelo: str | None = Field(default=None,max_length=150)
    numero_serie: str | None = Field(default=None,max_length=150)
    responsavel: str | None = Field(default=None,max_length=200)
    criticidade: Literal["BAIXA","MEDIA","ALTA","CRITICA"] | None = None
    ativo: bool = True

@router.get("/equipamentos")
def equipamentos(user=Depends(authenticated)):
    if not any(pode(user,k) for k in ("equip_ver","chamados_criar","os_criar","os_editar","modelos_ver","modelos_editar","preventivas_ver","preventivas_editar")):
        raise HTTPException(403,"Cadastro indisponivel")
    with connect() as db:
        if not pode(user,"equip_ver"):
            return db.execute("SELECT id,nome,tag,setor_id,ativo FROM pcm.equipamento WHERE ativo ORDER BY nome,id").fetchall()
        return db.execute("""
            SELECT e.id,e.origem,e.cps_codigo,e.nome,e.tag,e.setor_id,
                   e.localizacao,e.fabricante,e.modelo,e.numero_serie,e.criticidade,e.ativo,e.responsavel,
                   s.nome AS setor
            FROM pcm.equipamento e LEFT JOIN pcm.setor s ON s.id=e.setor_id
            WHERE e.ativo OR %s ORDER BY e.nome,e.id
        """,(pode(user,"equip_editar"),)).fetchall()

def save_equipamento(body,equipamento_id=None):
    nome=body.nome.strip()
    if not nome:
        raise HTTPException(422,"Nome obrigatorio")
    vals=tuple((v.strip() or None) if isinstance(v,str) else v for v in
               (body.tag,body.setor_id,body.localizacao,body.fabricante,body.modelo,body.numero_serie,body.criticidade,body.responsavel))
    with connect() as db:
        if body.setor_id is not None and not db.execute("SELECT 1 FROM pcm.setor WHERE id=%s",(body.setor_id,)).fetchone():
            raise HTTPException(422,"Setor inexistente")
        if equipamento_id is None:
            return db.execute("""
                INSERT INTO pcm.equipamento(origem,nome,tag,setor_id,localizacao,fabricante,modelo,numero_serie,criticidade,responsavel,ativo)
                VALUES ('PCM',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
            """,(nome,*vals,body.ativo)).fetchone()
        old=db.execute("SELECT origem FROM pcm.equipamento WHERE id=%s FOR UPDATE",(equipamento_id,)).fetchone()
        if not old:
            raise HTTPException(404,"Equipamento nao encontrado")
        return db.execute("""
            UPDATE pcm.equipamento SET nome=CASE WHEN origem='PCM' THEN %s ELSE nome END,
                tag=%s,setor_id=%s,localizacao=%s,fabricante=%s,modelo=%s,numero_serie=%s,criticidade=%s,responsavel=%s,
                ativo=CASE WHEN origem='PCM' THEN %s ELSE ativo END
            WHERE id=%s RETURNING id
        """,(nome,*vals,body.ativo,equipamento_id)).fetchone()

@router.post("/equipamentos",status_code=201)
def novo_equipamento(body:EquipamentoBody,user=Depends(authenticated)):
    exigir(user,"equip_editar")
    exigir(user,"equip_ver")
    return save_equipamento(body)

@router.put("/equipamentos/{equipamento_id}")
def editar_equipamento(equipamento_id:int,body:EquipamentoBody,user=Depends(authenticated)):
    exigir(user,"equip_editar")
    exigir(user,"equip_ver")
    return save_equipamento(body,equipamento_id)


@router.post("/equipamentos/sincronizar")
def sincronizar_equipamentos(user=Depends(authenticated)):
    exigir(user,"equip_sync")
    exigir(user,"equip_ver")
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
            num_nonnulls(e.tag,e.setor_id,e.localizacao,e.fabricante,e.modelo,e.numero_serie,e.criticidade,e.responsavel)>0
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
            "DELETE FROM pcm.equipamento e WHERE e.origem='CPS' AND e.cps_empresa<>'1' AND NOT "+protegidos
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
    exigir_chamado(user,"chamados_ver")
    with connect() as db:
        return db.execute("""
            SELECT c.id,c.solicitante_id,u.nome AS solicitante,c.setor_id,s.nome AS setor,
                   c.equipamento_id,e.nome AS equipamento,c.local_descricao,c.descricao,
                   c.equipamento_parado,c.impacto_producao,c.risco_acidente,
                   c.status,c.motivo,c.criado_em,v.os_id,o.status AS os_status,
                   CASE WHEN c.status='VINCULADO' AND o.status IS NOT NULL THEN o.status ELSE c.status END AS status_exibicao,
                   CASE WHEN c.status='VINCULADO' AND o.status='FINALIZADA' THEN COALESCE(o.validado_em,o.fim_real)
                        WHEN c.status='VINCULADO' AND o.status='CANCELADA' THEN hist.data_evento
                        ELSE NULL END AS encerrado_em
            FROM pcm.chamado c
            JOIN pcm.usuario u ON u.id=c.solicitante_id
            JOIN pcm.setor s ON s.id=c.setor_id
            LEFT JOIN pcm.equipamento e ON e.id=c.equipamento_id
            LEFT JOIN pcm.os_chamado v ON v.chamado_id=c.id
            LEFT JOIN pcm.ordem_servico o ON o.id=v.os_id
            LEFT JOIN LATERAL (
                SELECT h.data_evento FROM pcm.os_historico h
                WHERE h.os_id=o.id AND h.status_novo='CANCELADA'
                ORDER BY h.data_evento DESC,h.id DESC LIMIT 1
            ) hist ON o.status='CANCELADA'
            WHERE %s OR c.solicitante_id=%s
            ORDER BY c.criado_em DESC,c.id DESC
        """,(pode(user,"chamados_todos"),user["id"])).fetchall()

@router.post("/chamados",status_code=201)
def novo_chamado(body:ChamadoNovo,user=Depends(authenticated)):
    exigir_chamado(user,"chamados_criar")
    descricao=body.descricao.strip()
    local=None
    if not descricao:
        raise HTTPException(422,"Informe o problema")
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
        exigir(user,"chamados_ver")
        if body.status=="CANCELADO":exigir(user,"chamados_cancelar")
        gestor_atual=pode(user,"chamados_triagem") and (pode(user,"chamados_todos") or row["solicitante_id"]==user["id"])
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
                   (chamado_id,user["id"],pode(user,"chamados_todos"))).fetchone()
    if not row:
        raise HTTPException(404,"Chamado nao encontrado")

@router.get("/chamados/{chamado_id}/observacoes")
def observacoes_chamado(chamado_id:int,response:Response,user=Depends(authenticated)):
    exigir_chamado(user,"chamados_ver")
    response.headers["Cache-Control"]="no-store"
    with connect() as db:
        verifica_acesso_chamado(db,chamado_id,user)
        return db.execute("""
            SELECT id,usuario_id,usuario_nome,observacao,criado_em,os_origem_id,tipo
            FROM pcm.chamado_observacao
            WHERE chamado_id=%s ORDER BY criado_em DESC,id DESC
        """,(chamado_id,)).fetchall()

@router.post("/chamados/{chamado_id}/observacoes",status_code=201)
def nova_observacao_chamado(chamado_id:int,body:ChamadoObservacao,user=Depends(authenticated)):
    exigir_chamado(user,"chamados_observar")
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


# Ordens de servico e Kanban
NaturezaOS=Literal["CORRETIVA","PREVENTIVA","PREDITIVA","MELHORIA","INSTALACAO","INSPECAO"]
PrioridadeOS=Literal["URGENTE","ALTA","MEDIA","BAIXA"]
StatusOS=Literal["A_PLANEJAR","PROGRAMADA","EM_EXECUCAO","AGUARDANDO_COMPRA","AGUARDANDO_TERCEIRO","PARALISADA","AGUARDANDO_VALIDACAO","FINALIZADA","CANCELADA"]
OS_TERMINAIS={"FINALIZADA","CANCELADA"}
OS_TRANSICOES={
    "A_PLANEJAR":{"PROGRAMADA","EM_EXECUCAO","AGUARDANDO_COMPRA","AGUARDANDO_TERCEIRO","CANCELADA"},
    "PROGRAMADA":{"A_PLANEJAR","EM_EXECUCAO","AGUARDANDO_COMPRA","AGUARDANDO_TERCEIRO","CANCELADA"},
    "EM_EXECUCAO":{"PROGRAMADA","AGUARDANDO_COMPRA","AGUARDANDO_TERCEIRO","PARALISADA","AGUARDANDO_VALIDACAO","CANCELADA"},
    "AGUARDANDO_COMPRA":{"A_PLANEJAR","PROGRAMADA","EM_EXECUCAO","AGUARDANDO_TERCEIRO","PARALISADA","CANCELADA"},
    "AGUARDANDO_TERCEIRO":{"A_PLANEJAR","PROGRAMADA","EM_EXECUCAO","AGUARDANDO_COMPRA","PARALISADA","CANCELADA"},
    "PARALISADA":{"A_PLANEJAR","PROGRAMADA","EM_EXECUCAO","AGUARDANDO_COMPRA","AGUARDANDO_TERCEIRO","CANCELADA"},
    "AGUARDANDO_VALIDACAO":{"FINALIZADA","EM_EXECUCAO","CANCELADA"},
}

class OSBody(BaseModel):
    titulo:str=Field(min_length=1,max_length=200)
    descricao:str=Field(min_length=1,max_length=10000)
    setor_id:int
    equipamento_id:int|None=None
    local_descricao:str|None=Field(default=None,max_length=300)
    natureza:NaturezaOS="CORRETIVA"
    especialidade:str|None=Field(default=None,max_length=150)
    prioridade:PrioridadeOS="MEDIA"
    previsto_inicio:datetime|None=None
    previsto_fim:datetime|None=None
    tecnicos:list[int]=Field(max_length=100)
    custo_previsto:Decimal|None=Field(default=None,ge=0,max_digits=18,decimal_places=2)

class OSNova(OSBody):
    chamado_id:int|None=None
    modelo_id:int|None=None

class OSStatusBody(BaseModel):
    status:StatusOS
    status_anterior:StatusOS
    observacao:str|None=Field(default=None,max_length=10000)

class OSPrazoBody(BaseModel):
    previsto_inicio:datetime|None=None
    previsto_fim:datetime|None=None

class OSVinculoBody(BaseModel):
    os_id:int

class OSItemBody(BaseModel):
    descricao:str=Field(min_length=1,max_length=2000)
    obrigatorio:bool=True
    horas_previstas:Decimal|None=Field(default=None,ge=0,max_digits=12,decimal_places=2)

class OSItemHoras(BaseModel):
    horas_previstas:Decimal|None=Field(...,ge=0,max_digits=12,decimal_places=2)

class OSItemResposta(BaseModel):
    resultado:Literal["EXECUTADA","NAO_EXECUTADA","NAO_APLICAVEL"]|None=None
    observacao:str|None=Field(default=None,max_length=4000)

def equipe_pcm(user=Depends(authenticated)):
    if user["perfil"] not in ("GESTOR","LIDER","TECNICO"):
        raise HTTPException(403,"Acesso exclusivo da manutencao")
    return user

def planejador_pcm(user=Depends(equipe_pcm)):
    if user["perfil"] not in ("GESTOR","LIDER"):
        raise HTTPException(403,"Acesso exclusivo do gestor ou lider")
    return user

def os_acesso(db,os_id,user,lock=False):
    row=db.execute("""
        SELECT o.* FROM pcm.ordem_servico o
        WHERE o.id=%s AND (%s OR (%s='LIDER' AND o.criado_por=%s) OR (%s='TECNICO' AND EXISTS(
            SELECT 1 FROM pcm.os_responsavel r WHERE r.os_id=o.id AND r.usuario_id=%s AND r.papel='TECNICO'
        )))
    """+(" FOR UPDATE OF o" if lock else ""),(os_id,pode(user,"os_todas"),user["perfil"],user["id"],user["perfil"],user["id"])).fetchone()
    if not row:
        raise HTTPException(404,"OS nao encontrada")
    return row

def os_editar_aberta(row):
    if row["status"] in OS_TERMINAIS:
        raise HTTPException(409,"OS encerrada ou cancelada")

def os_validar_datas(inicio,fim):
    if (inicio and inicio.utcoffset() is None) or (fim and fim.utcoffset() is None):
        raise HTTPException(422,"Informe datas com fuso horario")
    if fim and inicio and fim<inicio:
        raise HTTPException(422,"Termino anterior ao inicio")

def os_dados(db,body):
    titulo=body.titulo.strip()
    desc=body.descricao.strip()
    local=None
    if not titulo or not desc:
        raise HTTPException(422,"Informe titulo e descricao")
    os_validar_datas(body.previsto_inicio,body.previsto_fim)
    if not db.execute("SELECT 1 FROM pcm.setor WHERE id=%s AND ativo",(body.setor_id,)).fetchone():
        raise HTTPException(422,"Selecione um setor ativo")
    if body.equipamento_id is not None and not db.execute("SELECT 1 FROM pcm.equipamento WHERE id=%s AND ativo",(body.equipamento_id,)).fetchone():
        raise HTTPException(422,"Selecione um equipamento ativo")
    ids=[]
    for papel,grupo in (("TECNICO",body.tecnicos),):
        grupo=sorted(set(grupo))
        if grupo:
            encontrados=db.execute("SELECT id FROM pcm.usuario WHERE id=ANY(%s::bigint[]) AND ativo AND perfil=%s",(grupo,papel)).fetchall()
            if len(encontrados)!=len(grupo):
                raise HTTPException(422,"Responsavel inativo ou com perfil incompatível: "+papel)
        ids.extend((i,papel) for i in grupo)
    return (titulo,desc,body.equipamento_id,body.setor_id,local,body.natureza,
            (body.especialidade or "").strip() or None,body.prioridade,body.previsto_inicio,body.previsto_fim),ids

def os_salvar_responsaveis(db,os_id,ids):
    db.execute("DELETE FROM pcm.os_responsavel WHERE os_id=%s AND papel='TECNICO'",(os_id,))
    with db.cursor() as cur:
        cur.executemany("INSERT INTO pcm.os_responsavel(os_id,usuario_id,papel) VALUES (%s,%s,%s) ON CONFLICT(os_id,usuario_id) DO UPDATE SET papel=excluded.papel",[(os_id,i,papel) for i,papel in ids])

def os_vincular(db,chamado_id,os_id,user):
    c=db.execute("SELECT * FROM pcm.chamado WHERE id=%s FOR UPDATE",(chamado_id,)).fetchone()
    if not c:
        raise HTTPException(404,"Chamado nao encontrado")
    if c["status"] not in ("ABERTO","EM_ANALISE"):
        raise HTTPException(409,"Chamado nao esta disponivel para vinculacao")
    if db.execute("SELECT 1 FROM pcm.os_chamado WHERE chamado_id=%s",(chamado_id,)).fetchone():
        raise HTTPException(409,"Chamado ja vinculado")
    o=db.execute("SELECT setor_id,equipamento_id,criado_em,criado_por FROM pcm.ordem_servico WHERE id=%s",(os_id,)).fetchone()
    if c["setor_id"]!=o["setor_id"] or (c["equipamento_id"] is not None and c["equipamento_id"]!=o["equipamento_id"]):
        raise HTTPException(409,"Setor ou equipamento do chamado difere da OS")
    db.execute("INSERT INTO pcm.os_chamado(chamado_id,os_id) VALUES (%s,%s)",(chamado_id,os_id))
    db.execute("UPDATE pcm.chamado SET status='VINCULADO',motivo=NULL WHERE id=%s",(chamado_id,))
    db.execute("""
        INSERT INTO pcm.chamado_observacao(chamado_id,usuario_id,usuario_nome,observacao,criado_em,os_origem_id,tipo)
        SELECT %s,o.criado_por,u.nome,'OS #'||o.id||' aberta em '||
           to_char(o.criado_em AT TIME ZONE 'America/Sao_Paulo','DD/MM/YYYY HH24:MI:SS'),
           o.criado_em,o.id,'OS_ABERTURA'
        FROM pcm.ordem_servico o JOIN pcm.usuario u ON u.id=o.criado_por WHERE o.id=%s
        ON CONFLICT DO NOTHING
    """,(chamado_id,os_id))
    os_evento(db,os_id,user,"VINCULO","Chamado #"+str(chamado_id)+" vinculado.")

@router.get("/os/responsaveis")
def os_responsaveis(user=Depends(authenticated)):
    exigir(user,"os_ver")
    if not any(pode(user,p) for p in ("os_criar","os_editar","os_tecnicos")):
        raise HTTPException(403,"Funcionalidade nao habilitada")
    with connect() as db:
        return db.execute("SELECT id,nome,perfil FROM pcm.usuario WHERE ativo AND perfil='TECNICO' ORDER BY nome").fetchall()

@router.get("/os")
def listar_os(response:Response,user=Depends(authenticated)):
    exigir_os(user,"os_ver")
    response.headers["Cache-Control"]="no-store"
    with connect() as db:
        rows=db.execute("""
            SELECT o.*,s.nome AS setor,e.nome AS equipamento,
              COALESCE(r.responsaveis,'[]'::jsonb) AS responsaveis,
              COALESCE(c.chamados,'[]'::jsonb) AS chamados,
              COALESCE(k.total,0) AS checklist_total,COALESCE(k.respondidos,0) AS checklist_respondidos,
              k.horas_total AS horas_checklist_previstas,
              CASE WHEN k.horas_total IS NOT NULL THEN COALESCE(k.horas_executadas,0) END AS horas_checklist_executadas,
              CASE WHEN k.horas_total IS NOT NULL THEN COALESCE(k.horas_nao_aplicaveis,0) END AS horas_checklist_nao_aplicaveis,
              CASE WHEN k.horas_total IS NOT NULL THEN COALESCE(k.horas_pendentes,0) END AS horas_checklist_pendentes,
              k.sem_previsao AS checklist_sem_previsao,
              p.plano_id AS preventiva_plano_id,p.data_prevista AS preventiva_data
            FROM pcm.ordem_servico o
            JOIN pcm.setor s ON s.id=o.setor_id
            LEFT JOIN pcm.equipamento e ON e.id=o.equipamento_id
            LEFT JOIN LATERAL (
                SELECT jsonb_agg(jsonb_build_object('id',u.id,'nome',u.nome,'papel',x.papel,'ativo',u.ativo,'perfil',u.perfil) ORDER BY u.nome) AS responsaveis
                FROM pcm.os_responsavel x JOIN pcm.usuario u ON u.id=x.usuario_id WHERE x.os_id=o.id AND x.papel='TECNICO'
            ) r ON true
            LEFT JOIN LATERAL (
                SELECT jsonb_agg(x.chamado_id ORDER BY x.chamado_id) AS chamados FROM pcm.os_chamado x WHERE x.os_id=o.id
            ) c ON true
            LEFT JOIN pcm.preventiva_ocorrencia p ON p.os_id=o.id
            LEFT JOIN LATERAL (
                SELECT count(*) AS total,count(*) FILTER(WHERE respondido_em IS NOT NULL AND resultado IS NOT NULL AND resultado<>'NAO_EXECUTADA') AS respondidos,
                  sum(horas_previstas) AS horas_total,
                  sum(horas_previstas) FILTER(WHERE resultado='EXECUTADA') AS horas_executadas,
                  sum(horas_previstas) FILTER(WHERE resultado='NAO_APLICAVEL') AS horas_nao_aplicaveis,
                  sum(horas_previstas) FILTER(WHERE resultado IS NULL OR resultado NOT IN ('EXECUTADA','NAO_APLICAVEL')) AS horas_pendentes,
                  count(*) FILTER(WHERE horas_previstas IS NULL) AS sem_previsao
                FROM pcm.os_checklist_item WHERE os_id=o.id
            ) k ON true
            WHERE %s OR (%s='LIDER' AND o.criado_por=%s) OR (%s='TECNICO' AND EXISTS(SELECT 1 FROM pcm.os_responsavel x WHERE x.os_id=o.id AND x.usuario_id=%s AND x.papel='TECNICO'))
            ORDER BY CASE o.prioridade WHEN 'URGENTE' THEN 0 WHEN 'ALTA' THEN 1 WHEN 'MEDIA' THEN 2 ELSE 3 END,
                     o.previsto_fim NULLS LAST,o.id DESC
        """,(pode(user,"os_todas"),user["perfil"],user["id"],user["perfil"],user["id"])).fetchall()
    for row in rows:
        row["horas_previstas_legado"]=row.pop("horas_previstas",None)
        row["horas_previstas"]=row["horas_checklist_previstas"]
        if not pode(user,"os_custo_previsto_ver"):row.pop("custo_previsto",None)
    return rows

@router.post("/os",status_code=201)
def criar_os(body:OSNova,user=Depends(authenticated)):
    exigir_os(user,"os_criar")
    with connect() as db:
        if body.chamado_id is not None:
            exigir(user,"chamados_ver")
            verifica_acesso_chamado(db,body.chamado_id,user)
        if not pode(user,"os_todas") and user["perfil"]=="TECNICO" and user["id"] not in body.tecnicos:
            raise HTTPException(422,"Inclua seu usuario como tecnico da nova OS")
        if user["perfil"]=="SOLICITANTE":
            raise HTTPException(403,"Solicitante nao pode assumir OS")
        if not pode(user,"os_tecnicos") and set(body.tecnicos)-({user["id"]} if user["perfil"]=="TECNICO" else set()):
            raise HTTPException(403,"Sem permissao para atribuir tecnicos")
        if (body.previsto_inicio or body.previsto_fim) and not pode(user,"os_programar"):
            raise HTTPException(403,"Sem permissao de programacao")
        dados,ids=os_dados(db,body)
        if "custo_previsto" in body.model_fields_set:
            exigir(user,"os_custo_previsto_ver");exigir(user,"os_custo_previsto_editar")
        row=db.execute("""
            INSERT INTO pcm.ordem_servico(titulo,descricao,equipamento_id,setor_id,local_descricao,
                natureza,especialidade,prioridade,previsto_inicio,previsto_fim,custo_previsto,criado_por,atualizado_por)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id,status
        """,(*dados,body.custo_previsto,user["id"],user["id"])).fetchone()
        os_salvar_responsaveis(db,row["id"],ids)
        if body.custo_previsto is not None:os_evento(db,row["id"],user,"EDICAO",f"Custo previsto: (vazio) → {body.custo_previsto}")
        if body.modelo_id is not None:
            exigir(user,"modelos_aplicar")
            exigir(user,"os_checklist_criar")
            aplicar_modelo(db,row["id"],body.modelo_id,user,body.setor_id,body.equipamento_id,body.natureza)
        if body.chamado_id is not None:
            os_vincular(db,body.chamado_id,row["id"],user)
        return row

@router.put("/os/{os_id}")
def editar_os(os_id:int,body:OSBody,user=Depends(authenticated)):
    exigir_os(user,"os_editar")
    with connect() as db:
        old=os_acesso(db,os_id,user,True)
        os_editar_aberta(old)
        if old["status"]=="AGUARDANDO_VALIDACAO":
            raise HTTPException(409,"Retorne a OS para execucao antes de editar")
        dados,ids=os_dados(db,body)
        # Campo descontinuado: nao apagar informacoes historicas em edicoes.
        dados=(*dados[:4],old["local_descricao"],*dados[5:])
        custo=old["custo_previsto"]
        if "custo_previsto" in body.model_fields_set:
            exigir(user,"os_custo_previsto_ver");exigir(user,"os_custo_previsto_editar")
            custo=body.custo_previsto
        anteriores=os_atribuicoes(db,os_id)
        for papel,key in (("TECNICO","os_tecnicos"),):
            if {i for i,p in ids if p==papel}!={i for i,p in anteriores if p==papel} and not pode(user,key):
                raise HTTPException(403,"Sem permissao para alterar "+papel)
        if (body.previsto_inicio!=old["previsto_inicio"] or body.previsto_fim!=old["previsto_fim"]) and not pode(user,"os_programar"):
            raise HTTPException(403,"Sem permissao de programacao")
        if db.execute("SELECT 1 FROM pcm.os_chamado x JOIN pcm.chamado c ON c.id=x.chamado_id WHERE x.os_id=%s AND (c.setor_id<>%s OR (c.equipamento_id IS NOT NULL AND c.equipamento_id IS DISTINCT FROM %s::bigint)) LIMIT 1",(os_id,body.setor_id,body.equipamento_id)).fetchone():
            raise HTTPException(409,"Nao altere setor ou equipamento de uma OS com chamado incompatível")
        if old["status"]=="PROGRAMADA" and not (body.previsto_inicio and body.previsto_fim):
            raise HTTPException(422,"OS programada exige inicio e termino previstos")
        db.execute("""
            UPDATE pcm.ordem_servico SET titulo=%s,descricao=%s,equipamento_id=%s,setor_id=%s,
             local_descricao=%s,natureza=%s,especialidade=%s,prioridade=%s,previsto_inicio=%s,previsto_fim=%s,custo_previsto=%s,atualizado_por=%s WHERE id=%s
        """,(*dados,custo,user["id"],os_id))
        os_salvar_responsaveis(db,os_id,ids)
        novo=db.execute("SELECT * FROM pcm.ordem_servico WHERE id=%s",(os_id,)).fetchone()
        os_auditar_edicao(db,os_id,user,old,novo,anteriores,os_atribuicoes(db,os_id),"EDICAO")
    return {"id":os_id}

@router.patch("/os/{os_id}/status")
def mover_os(os_id:int,body:OSStatusBody,user=Depends(authenticated)):
    exigir(user,"os_ver")
    with connect() as db:
        old=os_acesso(db,os_id,user,True)
        atual=old["status"]
        novo=body.status
        obs=(body.observacao or "").strip() or None
        if atual!=body.status_anterior:
            raise HTTPException(409,"Status alterado por outro usuario. Atualize o quadro.")
        if novo==atual:
            return {"id":os_id,"status":atual}
        if novo not in OS_TRANSICOES.get(atual,set()):
            raise HTTPException(409,"Movimentacao nao permitida")
        if novo=="FINALIZADA":
            exigir(user,"os_validar")
        elif atual=="AGUARDANDO_VALIDACAO" and novo=="EM_EXECUCAO":
            exigir(user,"os_retornar_validacao")
        elif novo=="CANCELADA":
            exigir(user,"os_cancelar")
        else:
            exigir(user,"os_mover")
        if novo in ("A_PLANEJAR","PROGRAMADA"):exigir(user,"os_programar")
        if novo=="PROGRAMADA" and not (old["previsto_inicio"] and old["previsto_fim"]):
            raise HTTPException(422,"Informe inicio e termino previstos")
        if novo=="AGUARDANDO_VALIDACAO":
            if not obs:
                raise HTTPException(422,"Informe a conclusao tecnica")
            if db.execute("SELECT 1 FROM pcm.os_checklist_item WHERE os_id=%s AND obrigatorio AND (respondido_em IS NULL OR resultado IS NULL OR resultado='NAO_EXECUTADA') LIMIT 1",(os_id,)).fetchone():
                raise HTTPException(409,"Checklist obrigatorio pendente")
        if novo=="FINALIZADA" and db.execute("SELECT 1 FROM pcm.os_checklist_item WHERE os_id=%s AND obrigatorio AND (respondido_em IS NULL OR resultado IS NULL OR resultado='NAO_EXECUTADA') LIMIT 1",(os_id,)).fetchone():
            raise HTTPException(409,"Checklist obrigatorio pendente")
        if (novo=="CANCELADA" or atual=="AGUARDANDO_VALIDACAO" and novo=="EM_EXECUCAO") and not obs:
            raise HTTPException(422,"Informe o motivo")
        db.execute("""
            UPDATE pcm.ordem_servico SET status=%s,atualizado_por=%s,
              inicio_real=CASE WHEN %s='EM_EXECUCAO' THEN COALESCE(inicio_real,now()) ELSE inicio_real END,
              fim_real=CASE WHEN %s='AGUARDANDO_VALIDACAO' THEN now() WHEN %s='EM_EXECUCAO' THEN NULL ELSE fim_real END,
              conclusao_tecnica=CASE WHEN %s='AGUARDANDO_VALIDACAO' THEN %s ELSE conclusao_tecnica END,
              observacao_validacao=CASE WHEN %s IN ('FINALIZADA','CANCELADA') OR (%s='AGUARDANDO_VALIDACAO' AND %s='EM_EXECUCAO') THEN %s ELSE observacao_validacao END
            WHERE id=%s
        """,(novo,user["id"],novo,novo,novo,novo,obs,novo,atual,novo,obs,os_id))
        if obs:
            os_evento(db,os_id,user,"STATUS",atual+" → "+novo+": "+obs)
    return {"id":os_id,"status":novo}

@router.patch("/os/{os_id}/programacao")
def os_programacao(os_id:int,body:OSPrazoBody,user=Depends(authenticated)):
    exigir_os(user,"os_programar")
    os_validar_datas(body.previsto_inicio,body.previsto_fim)
    with connect() as db:
        old=os_acesso(db,os_id,user,True)
        os_editar_aberta(old)
        if old["status"]=="AGUARDANDO_VALIDACAO":
            raise HTTPException(409,"OS aguardando validacao")
        if old["status"]=="PROGRAMADA" and not (body.previsto_inicio and body.previsto_fim):
            raise HTTPException(422,"OS programada exige inicio e termino previstos")
        db.execute("UPDATE pcm.ordem_servico SET previsto_inicio=%s,previsto_fim=%s,atualizado_por=%s WHERE id=%s",
                   (body.previsto_inicio,body.previsto_fim,user["id"],os_id))
        novo=db.execute("SELECT * FROM pcm.ordem_servico WHERE id=%s",(os_id,)).fetchone()
        os_auditar_edicao(db,os_id,user,old,novo,[],[],"PROGRAMACAO")
    return {"id":os_id}

@router.post("/chamados/{chamado_id}/vincular-os")
def vincular_os_existente(chamado_id:int,body:OSVinculoBody,user=Depends(authenticated)):
    exigir_os(user,"os_vincular")
    exigir(user,"chamados_ver")
    with connect() as db:
        verifica_acesso_chamado(db,chamado_id,user)
        row=os_acesso(db,body.os_id,user,True)
        os_editar_aberta(row)
        if row["status"]=="AGUARDANDO_VALIDACAO":
            raise HTTPException(409,"OS aguardando validacao")
        os_vincular(db,chamado_id,body.os_id,user)
    return {"id":body.os_id}

@router.get("/os/{os_id}/historico")
def historico_os(os_id:int,user=Depends(authenticated)):
    exigir_os(user,"os_ver")
    with connect() as db:
        os_acesso(db,os_id,user)
        return db.execute("""
            SELECT h.id,h.status_anterior,h.status_novo,h.data_evento,u.nome AS usuario
            FROM pcm.os_historico h JOIN pcm.usuario u ON u.id=h.usuario_id
            WHERE h.os_id=%s ORDER BY h.data_evento DESC,h.id DESC
        """,(os_id,)).fetchall()

@router.get("/os/{os_id}/checklist")
def os_checklist(os_id:int,user=Depends(authenticated)):
    exigir_os(user,"os_ver")
    with connect() as db:
        os_acesso(db,os_id,user)
        return db.execute("""
            SELECT i.*,u.nome AS respondido_nome FROM pcm.os_checklist_item i
            LEFT JOIN pcm.usuario u ON u.id=i.respondido_por
            WHERE i.os_id=%s ORDER BY i.ordem,i.id
        """,(os_id,)).fetchall()

@router.post("/os/{os_id}/checklist",status_code=201)
def os_novo_item(os_id:int,body:OSItemBody,user=Depends(authenticated)):
    exigir_os(user,"os_checklist_criar")
    desc=body.descricao.strip()
    if not desc:
        raise HTTPException(422,"Informe a atividade")
    with connect() as db:
        old=os_acesso(db,os_id,user,True)
        os_editar_aberta(old)
        if old["status"]=="AGUARDANDO_VALIDACAO":
            raise HTTPException(409,"OS aguardando validacao")
        row=db.execute("""
            INSERT INTO pcm.os_checklist_item(os_id,ordem,descricao,tipo,obrigatorio,horas_previstas)
            VALUES (%s,(SELECT COALESCE(max(ordem),0)+1 FROM pcm.os_checklist_item WHERE os_id=%s),%s,'CONFIRMACAO',%s,%s)
            RETURNING id
        """,(os_id,os_id,desc,body.obrigatorio,body.horas_previstas)).fetchone()
        os_evento(db,os_id,user,"CHECKLIST",f"Atividade adicionada: {desc} | Horas previstas: {body.horas_previstas if body.horas_previstas is not None else 'sem previsao'}")
        return row

@router.patch("/os/{os_id}/checklist/{item_id}/horas")
def os_item_horas(os_id:int,item_id:int,body:OSItemHoras,user=Depends(authenticated)):
    exigir_os(user,"os_checklist_criar")
    with connect() as db:
        o=os_acesso(db,os_id,user,True);os_editar_aberta(o)
        if o["status"]=="AGUARDANDO_VALIDACAO":raise HTTPException(409,"OS aguardando validacao")
        i=db.execute("SELECT descricao,horas_previstas FROM pcm.os_checklist_item WHERE id=%s AND os_id=%s FOR UPDATE",(item_id,os_id)).fetchone()
        if not i:raise HTTPException(404,"Atividade nao encontrada")
        if i["horas_previstas"]!=body.horas_previstas:
            db.execute("UPDATE pcm.os_checklist_item SET horas_previstas=%s WHERE id=%s AND os_id=%s",(body.horas_previstas,item_id,os_id))
            os_evento(db,os_id,user,"CHECKLIST",f"Horas previstas: {i['descricao']} | {i['horas_previstas']} → {body.horas_previstas}")
        return {"id":item_id,"horas_previstas":body.horas_previstas}

@router.patch("/os/{os_id}/checklist/{item_id}")
def os_responder_item(os_id:int,item_id:int,body:OSItemResposta,user=Depends(authenticated)):
    exigir_os(user,"os_checklist_marcar")
    obs=(body.observacao or "").strip() or None
    if body.resultado in ("NAO_APLICAVEL","NAO_EXECUTADA") and not obs:
        raise HTTPException(422,"Informe a justificativa")
    with connect() as db:
        old=os_acesso(db,os_id,user,True)
        os_editar_aberta(old)
        if old["status"]!="EM_EXECUCAO":
            raise HTTPException(409,"Checklist disponivel somente durante a execucao")
        anterior=db.execute("""
            SELECT descricao,resultado,observacao FROM pcm.os_checklist_item
            WHERE os_id=%s AND id=%s AND tipo='CONFIRMACAO' FOR UPDATE
        """,(os_id,item_id)).fetchone()
        if not anterior:
            raise HTTPException(404,"Atividade nao encontrada")
        row=db.execute("""
            UPDATE pcm.os_checklist_item SET resultado=%s,observacao=%s,
            respondido_por=CASE WHEN %s::text IS NULL THEN NULL ELSE %s END,
            respondido_em=CASE WHEN %s::text IS NULL THEN NULL ELSE now() END
            WHERE os_id=%s AND id=%s AND tipo='CONFIRMACAO' RETURNING id
        """,(body.resultado,obs,body.resultado,user["id"],body.resultado,os_id,item_id)).fetchone()
        if not row:
            raise HTTPException(404,"Atividade nao encontrada")
        labels={None:"Pendente","EXECUTADA":"Executada","NAO_EXECUTADA":"Não executada","NAO_APLICAVEL":"Não aplicável"}
        antes=anterior["resultado"] or None
        acao="Desmarcou" if body.resultado is None else "Marcou" if body.resultado=="EXECUTADA" else "Registrou resultado"
        texto=acao+": "+anterior["descricao"]+"\n"+labels.get(antes,antes)+" → "+labels[body.resultado]
        if obs:
            texto+="\nJustificativa: "+obs
        os_evento(db,os_id,user,"CHECKLIST",texto)
        # O lock da OS serializa respostas e a transicao automatica na mesma transacao.
        checklist=db.execute("""
            SELECT count(*) AS total,
                   count(*) FILTER(WHERE respondido_em IS NOT NULL
                       AND resultado IN ('EXECUTADA','NAO_APLICAVEL')) AS concluidos
            FROM pcm.os_checklist_item WHERE os_id=%s
        """,(os_id,)).fetchone()
        if body.resultado in ("EXECUTADA","NAO_APLICAVEL") and checklist["total"]>0 and checklist["total"]==checklist["concluidos"]:
            conclusao="Checklist concluido integralmente. Encaminhado automaticamente para validacao."
            db.execute("""
                UPDATE pcm.ordem_servico
                SET status='AGUARDANDO_VALIDACAO',atualizado_por=%s,fim_real=now(),
                    conclusao_tecnica=COALESCE(NULLIF(trim(conclusao_tecnica),''),%s)
                WHERE id=%s
            """,(user["id"],conclusao,os_id))
            os_evento(db,os_id,user,"STATUS",conclusao)
            return {**row,"status":"AGUARDANDO_VALIDACAO","validacao_automatica":True}
        return {**row,"status":old["status"],"validacao_automatica":False}


# Historico de OS: dados internos e compartilhamento explicito.
def os_evento(db,os_id,user,tipo,texto,compartilhado=False):
    return db.execute("""
        INSERT INTO pcm.os_evento(os_id,usuario_id,usuario_nome,tipo,texto,compartilhado)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING id,criado_em
    """,(os_id,user["id"],user["nome"],tipo,texto,compartilhado)).fetchone()

def os_atribuicoes(db,os_id):
    return [(r["usuario_id"],r["papel"]) for r in db.execute("SELECT usuario_id,papel FROM pcm.os_responsavel WHERE os_id=%s",(os_id,)).fetchall()]

def os_auditar_edicao(db,os_id,user,old,new,antes,depois,tipo):
    labels={"titulo":"Titulo","descricao":"Descricao","equipamento_id":"Equipamento","setor_id":"Setor","local_descricao":"Local",
            "natureza":"Natureza","especialidade":"Especialidade","prioridade":"Prioridade","previsto_inicio":"Inicio previsto","previsto_fim":"Termino previsto","horas_previstas":"Horas previstas"}
    def fmt(v):
        return str(v) if v is not None else "(vazio)"
    def nome_ref(campo,v):
        if v is None:return "(vazio)"
        if campo=="equipamento_id":
            r=db.execute("SELECT nome FROM pcm.equipamento WHERE id=%s",(v,)).fetchone()
        else:
            r=db.execute("SELECT nome FROM pcm.setor WHERE id=%s",(v,)).fetchone()
        return r["nome"] if r else fmt(v)
    dif=[]
    for campo,label in labels.items():
        if old[campo]!=new[campo]:
            a,b=old[campo],new[campo]
            if campo in ("equipamento_id","setor_id"):
                a,b=nome_ref(campo,a),nome_ref(campo,b)
            dif.append(label+": "+fmt(a)+" → "+fmt(b))
    for papel,label in (("LIDER","Lideres"),("TECNICO","Tecnicos"),("GESTOR","Gestores (atribuicao antiga)"),("LEGADO","Atribuicoes antigas")):
        a={i for i,p in antes if p==papel};b={i for i,p in depois if p==papel}
        if a!=b:
            def nomes(ids):
                if not ids:return "(nenhum)"
                return ", ".join(x["nome"] for x in db.execute("SELECT nome FROM pcm.usuario WHERE id=ANY(%s::bigint[]) ORDER BY nome,id",(list(ids),)).fetchall())
            dif.append(label+": "+nomes(a)+" → "+nomes(b))
    os_evento(db,os_id,user,tipo,"\n".join(dif) if dif else "Registro salvo sem alteracao de campos.")
    if old["custo_previsto"]!=new["custo_previsto"]:
        os_evento(db,os_id,user,"EDICAO","Custo previsto: "+fmt(old["custo_previsto"])+" → "+fmt(new["custo_previsto"]))

class OSObservacaoBody(BaseModel):
    observacao:str=Field(min_length=1,max_length=10000)
    compartilhar:bool=False

@router.get("/os/{os_id}/eventos")
def os_eventos(os_id:int,user=Depends(authenticated)):
    exigir_os(user,"os_ver")
    with connect() as db:
        os_acesso(db,os_id,user)
        rows=db.execute("SELECT id,usuario_nome,tipo,texto,compartilhado,criado_em FROM pcm.os_evento WHERE os_id=%s ORDER BY criado_em DESC,id DESC",(os_id,)).fetchall()
    if not pode(user,"os_custo_previsto_ver"):
        rows=[e for e in rows if not (e["tipo"]=="EDICAO" and e["texto"].startswith("Custo previsto: "))]
    return rows

@router.get("/os/{os_id}/historico-chamados")
def os_historico_chamados(os_id:int,user=Depends(authenticated)):
    exigir_os(user,"os_ver")
    with connect() as db:
        os_acesso(db,os_id,user)
        return db.execute("""
            SELECT c.id AS chamado_id,c.descricao,c.criado_em,u.nome AS solicitante,
                COALESCE((SELECT jsonb_agg(jsonb_build_object('id',a.id,'usuario_nome',a.usuario_nome,'observacao',a.observacao,'criado_em',a.criado_em,'tipo',a.tipo) ORDER BY a.criado_em DESC,a.id DESC)
                          FROM pcm.chamado_observacao a WHERE a.chamado_id=c.id),'[]'::jsonb) AS observacoes
            FROM pcm.os_chamado v JOIN pcm.chamado c ON c.id=v.chamado_id
            JOIN pcm.usuario u ON u.id=c.solicitante_id WHERE v.os_id=%s ORDER BY c.id
        """,(os_id,)).fetchall()

@router.post("/os/{os_id}/observacoes",status_code=201)
def os_nova_observacao(os_id:int,body:OSObservacaoBody,user=Depends(authenticated)):
    exigir_os(user,"os_observar")
    if body.compartilhar:exigir(user,"os_compartilhar")
    obs=body.observacao.strip()
    if not obs:raise HTTPException(422,"Informe uma observacao")
    with connect() as db:
        os_acesso(db,os_id,user,True)
        if body.compartilhar and not db.execute("SELECT 1 FROM pcm.os_chamado WHERE os_id=%s",(os_id,)).fetchone():
            raise HTTPException(409,"OS sem chamado vinculado")
        ev=os_evento(db,os_id,user,"OBSERVACAO",obs,body.compartilhar)
        if body.compartilhar:
            db.execute("""
                INSERT INTO pcm.chamado_observacao(chamado_id,usuario_id,usuario_nome,observacao,criado_em,os_origem_id,tipo)
                SELECT chamado_id,%s,%s,%s,%s,%s,'OS_OBSERVACAO'
                FROM pcm.os_chamado WHERE os_id=%s
            """,(user["id"],user["nome"],obs,ev["criado_em"],os_id,os_id))
        return ev


# Modelos versionados e manutencao preventiva
class ModeloBody(BaseModel):
    nome:str=Field(min_length=1,max_length=200)
    setor_id:int|None=None
    equipamento_id:int|None=None
    natureza:NaturezaOS|None=None
    itens:list[OSItemBody]=Field(min_length=1,max_length=300)

class ModeloAtivoBody(BaseModel):
    ativo:bool

class ModeloAplicarBody(BaseModel):
    modelo_id:int

def validar_escopo(db,setor_id,equipamento_id):
    if setor_id is not None and not db.execute("SELECT 1 FROM pcm.setor WHERE id=%s AND ativo",(setor_id,)).fetchone():
        raise HTTPException(422,"Selecione um setor ativo")
    if equipamento_id is not None:
        e=db.execute("SELECT setor_id FROM pcm.equipamento WHERE id=%s AND ativo",(equipamento_id,)).fetchone()
        if not e:
            raise HTTPException(422,"Selecione um equipamento ativo")
        if setor_id is not None and e["setor_id"] is not None and e["setor_id"]!=setor_id:
            raise HTTPException(422,"Equipamento pertence a outro setor")

def modelo_dados(db,mid,lock=False):
    m=db.execute("SELECT * FROM pcm.checklist_modelo WHERE id=%s"+(" FOR UPDATE" if lock else ""),(mid,)).fetchone()
    if not m:raise HTTPException(404,"Modelo nao encontrado")
    return m

def modelo_compativel(m,setor,equip,natureza):
    return all(m[k] is None or m[k]==v for k,v in (("setor_id",setor),("equipamento_id",equip),("natureza",natureza)))

def aplicar_modelo(db,os_id,mid,user,setor,equip,natureza,fixado=False):
    m=modelo_dados(db,mid,True)
    if (not m["ativo"] and not fixado) or not modelo_compativel(m,setor,equip,natureza):
        raise HTTPException(422,"Modelo inativo ou incompatível com a OS")
    if db.execute("""SELECT 1 FROM pcm.os_checklist_modelo a JOIN pcm.checklist_modelo x ON x.id=a.modelo_id
                     WHERE a.os_id=%s AND x.familia_id=%s""",(os_id,m["familia_id"])).fetchone():
        raise HTTPException(409,"Uma versao deste modelo ja foi aplicada")
    db.execute("INSERT INTO pcm.os_checklist_modelo(os_id,modelo_id,aplicado_por) VALUES (%s,%s,%s)",(os_id,mid,user["id"]))
    total=db.execute("""
        INSERT INTO pcm.os_checklist_item(os_id,modelo_item_id,ordem,descricao,tipo,obrigatorio,horas_previstas)
        SELECT %s,i.id,b.base+row_number() OVER(ORDER BY i.ordem,i.id),i.descricao,i.tipo,i.obrigatorio,i.horas_previstas
        FROM pcm.checklist_modelo_item i CROSS JOIN
          (SELECT COALESCE(max(ordem),0) AS base FROM pcm.os_checklist_item WHERE os_id=%s) b
        WHERE i.modelo_id=%s
    """,(os_id,os_id,mid)).rowcount
    if not total:raise HTTPException(422,"Modelo sem atividades")
    os_evento(db,os_id,user,"EDICAO",f"Modelo aplicado: {m['nome']} v{m['versao']} ({total} atividades)")
    return total

@router.get("/modelos")
def modelos(user=Depends(authenticated)):
    if not any(pode(user,k) for k in ("modelos_ver","modelos_aplicar","preventivas_ver","preventivas_editar")):
        raise HTTPException(403,"Sem acesso aos modelos")
    with connect() as db:
        return db.execute("""
            SELECT m.*,s.nome AS setor,e.nome AS equipamento,
                COALESCE(i.itens,'[]'::jsonb) AS itens
            FROM pcm.checklist_modelo m LEFT JOIN pcm.setor s ON s.id=m.setor_id
            LEFT JOIN pcm.equipamento e ON e.id=m.equipamento_id
            LEFT JOIN LATERAL (
                SELECT jsonb_agg(jsonb_build_object('descricao',descricao,'obrigatorio',obrigatorio,'tipo',tipo,'horas_previstas',horas_previstas) ORDER BY ordem,id) AS itens
                FROM pcm.checklist_modelo_item WHERE modelo_id=m.id
            ) i ON true
            WHERE %s OR m.ativo
            ORDER BY m.nome,m.versao DESC,m.id DESC
        """,(pode(user,"modelos_ver") or pode(user,"preventivas_ver") or pode(user,"preventivas_editar"),)).fetchall()

def salvar_modelo(db,body,user,anterior=None):
    nome=body.nome.strip()
    if not nome or any(not x.descricao.strip() for x in body.itens):
        raise HTTPException(422,"Informe nome e atividades")
    validar_escopo(db,body.setor_id,body.equipamento_id)
    familia=anterior["familia_id"] if anterior else None
    versao=anterior["versao"]+1 if anterior else 1
    if anterior:
        db.execute("SELECT id FROM pcm.checklist_modelo WHERE id=%s FOR UPDATE",(familia,)).fetchone()
        last=db.execute("SELECT max(versao) AS v FROM pcm.checklist_modelo WHERE familia_id=%s",(familia,)).fetchone()["v"]
        if anterior["versao"]!=last:raise HTTPException(409,"Edite a versao mais recente")
        db.execute("UPDATE pcm.checklist_modelo SET ativo=false WHERE familia_id=%s AND ativo",(familia,))
    row=db.execute("""
        INSERT INTO pcm.checklist_modelo(nome,setor_id,equipamento_id,natureza,versao,familia_id,criado_por)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id,versao
    """,(nome,body.setor_id,body.equipamento_id,body.natureza,versao,familia,user["id"])).fetchone()
    if familia is None:db.execute("UPDATE pcm.checklist_modelo SET familia_id=id WHERE id=%s",(row["id"],))
    with db.cursor() as cur:
        cur.executemany("INSERT INTO pcm.checklist_modelo_item(modelo_id,ordem,descricao,tipo,obrigatorio,horas_previstas) VALUES (%s,%s,%s,'CONFIRMACAO',%s,%s)",
                        [(row["id"],i+1,x.descricao.strip(),x.obrigatorio,x.horas_previstas) for i,x in enumerate(body.itens)])
    return row

@router.post("/modelos",status_code=201)
def criar_modelo(body:ModeloBody,user=Depends(authenticated)):
    exigir(user,"modelos_ver");exigir(user,"modelos_editar")
    with connect() as db:return salvar_modelo(db,body,user)

@router.put("/modelos/{mid}")
def versionar_modelo(mid:int,body:ModeloBody,user=Depends(authenticated)):
    exigir(user,"modelos_ver");exigir(user,"modelos_editar")
    with connect() as db:return salvar_modelo(db,body,user,modelo_dados(db,mid))

@router.patch("/modelos/{mid}/ativo")
def ativar_modelo(mid:int,body:ModeloAtivoBody,user=Depends(authenticated)):
    exigir(user,"modelos_ver");exigir(user,"modelos_editar")
    with connect() as db:
        m=modelo_dados(db,mid)
        db.execute("SELECT id FROM pcm.checklist_modelo WHERE id=%s FOR UPDATE",(m["familia_id"],)).fetchone()
        if db.execute("SELECT 1 FROM pcm.checklist_modelo WHERE familia_id=%s AND versao>%s",(m["familia_id"],m["versao"])).fetchone():
            raise HTTPException(409,"Somente a versao mais recente pode ser ativada ou desativada")
        db.execute("UPDATE pcm.checklist_modelo SET ativo=%s WHERE id=%s",(body.ativo,mid))
    return {"id":mid,"ativo":body.ativo}

@router.post("/os/{os_id}/modelo")
def os_modelo(os_id:int,body:ModeloAplicarBody,user=Depends(authenticated)):
    exigir_os(user,"modelos_aplicar");exigir(user,"os_checklist_criar")
    with connect() as db:
        o=os_acesso(db,os_id,user,True);os_editar_aberta(o)
        if o["status"]=="AGUARDANDO_VALIDACAO":raise HTTPException(409,"OS aguardando validacao")
        total=aplicar_modelo(db,os_id,body.modelo_id,user,o["setor_id"],o["equipamento_id"],o["natureza"])
        return {"total":total}

class PreventivaBody(BaseModel):
    nome:str=Field(min_length=1,max_length=200)
    descricao:str=Field(default="",max_length=10000)
    setor_id:int
    equipamento_id:int|None=None
    modelo_id:int
    prioridade:PrioridadeOS="MEDIA"
    intervalo:int=Field(ge=1,le=3650)
    unidade:Literal["DIAS","SEMANAS","MESES","ANOS"]
    proxima_data:date
    horario:time=time(8,0)
    duracao_min:int=Field(default=60,ge=1,le=10080)
    antecedencia:int=Field(default=7,ge=0,le=365)
    tecnicos:list[int]=Field(default_factory=list,max_length=100)
    ativo:bool=True
    proxima_original:date|None=None

def preventiva_tecnicos(db,pid):
    return db.execute("""SELECT u.id,u.nome,u.ativo,u.perfil FROM pcm.preventiva_tecnico t
                         JOIN pcm.usuario u ON u.id=t.usuario_id WHERE t.plano_id=%s ORDER BY u.nome""",(pid,)).fetchall()

def preventiva_validar(db,body,old=None):
    if not body.nome.strip():raise HTTPException(422,"Informe o nome do plano")
    if body.horario.tzinfo is not None:raise HTTPException(422,"Informe horario local")
    validar_escopo(db,body.setor_id,body.equipamento_id)
    m=modelo_dados(db,body.modelo_id)
    if (not m["ativo"] and (not old or old["modelo_id"]!=body.modelo_id)) or not modelo_compativel(m,body.setor_id,body.equipamento_id,"PREVENTIVA"):
        raise HTTPException(422,"Modelo inativo ou incompatível com a preventiva")
    if not db.execute("SELECT 1 FROM pcm.checklist_modelo_item WHERE modelo_id=%s LIMIT 1",(m["id"],)).fetchone():
        raise HTTPException(422,"Modelo sem atividades")
    ids=sorted(set(body.tecnicos))
    if ids and len(db.execute("SELECT id FROM pcm.usuario WHERE id=ANY(%s::bigint[]) AND ativo AND perfil='TECNICO'",(ids,)).fetchall())!=len(ids):
        raise HTTPException(422,"Selecione tecnicos ativos")
    return ids

@router.get("/preventivas/tecnicos")
def preventiva_lista_tecnicos(user=Depends(authenticated)):
    exigir(user,"preventivas_ver");exigir(user,"preventivas_editar")
    with connect() as db:
        return db.execute("SELECT id,nome,perfil FROM pcm.usuario WHERE ativo AND perfil='TECNICO' ORDER BY nome").fetchall()

@router.get("/preventivas")
def preventivas(user=Depends(authenticated)):
    exigir(user,"preventivas_ver")
    with connect() as db:
        return db.execute("""
            SELECT p.*,s.nome AS setor,e.nome AS equipamento,m.nome AS modelo,m.versao AS modelo_versao,m.ativo AS modelo_ativo,
              COALESCE(t.tecnicos,'[]'::jsonb) AS tecnicos,
              COALESCE(h.total,0) AS total,COALESCE(h.finalizadas,0) AS finalizadas,COALESCE(h.no_prazo,0) AS no_prazo,
              COALESCE(h.vencidas,0) AS vencidas,COALESCE(h.canceladas,0) AS canceladas,
              COALESCE(h.devidas,0) AS devidas,COALESCE(h.cumpridas,0) AS cumpridas
            FROM pcm.preventiva_plano p JOIN pcm.setor s ON s.id=p.setor_id
            LEFT JOIN pcm.equipamento e ON e.id=p.equipamento_id
            JOIN pcm.checklist_modelo m ON m.id=p.modelo_id
            LEFT JOIN LATERAL(SELECT jsonb_agg(jsonb_build_object('id',u.id,'nome',u.nome,'ativo',u.ativo,'perfil',u.perfil) ORDER BY u.nome) AS tecnicos
              FROM pcm.preventiva_tecnico t JOIN pcm.usuario u ON u.id=t.usuario_id WHERE t.plano_id=p.id)t ON true
            LEFT JOIN LATERAL(SELECT count(*) AS total,count(*) FILTER(WHERE o.status='FINALIZADA') AS finalizadas,
              count(*) FILTER(WHERE o.status='FINALIZADA' AND o.fim_real<=x.previsto_fim_original) AS no_prazo,
              count(*) FILTER(WHERE o.status NOT IN ('FINALIZADA','CANCELADA') AND x.previsto_fim_original<now()) AS vencidas,
              count(*) FILTER(WHERE x.previsto_fim_original<=now()) AS devidas,
              count(*) FILTER(WHERE x.previsto_fim_original<=now() AND o.status='FINALIZADA' AND o.fim_real<=x.previsto_fim_original) AS cumpridas,
              count(*) FILTER(WHERE o.status='CANCELADA') AS canceladas
              FROM pcm.preventiva_ocorrencia x JOIN pcm.ordem_servico o ON o.id=x.os_id WHERE x.plano_id=p.id)h ON true
            ORDER BY p.ativo DESC,p.proxima_data,p.nome
        """).fetchall()

def preventiva_salvar(db,body,user,pid=None):
    old=None
    if pid is not None:
        old=db.execute("SELECT * FROM pcm.preventiva_plano WHERE id=%s FOR UPDATE",(pid,)).fetchone()
        if not old:raise HTTPException(404,"Plano nao encontrado")
        if body.proxima_original is not None and old["proxima_data"]!=body.proxima_original:
            raise HTTPException(409,"Plano avancou automaticamente. Atualize a tela antes de editar.")
    ids=preventiva_validar(db,body,old)
    reset=not old or any(old[k]!=getattr(body,k) for k in ("intervalo","unidade","proxima_data"))
    base=body.proxima_data if reset else old["data_base"]
    values=(body.nome.strip(),body.descricao.strip(),body.setor_id,body.equipamento_id,body.modelo_id,body.prioridade,body.intervalo,body.unidade,base,body.proxima_data,body.horario,body.duracao_min,body.antecedencia,body.ativo)
    if old:
        db.execute("""UPDATE pcm.preventiva_plano SET nome=%s,descricao=%s,setor_id=%s,equipamento_id=%s,modelo_id=%s,prioridade=%s,
          intervalo=%s,unidade=%s,data_base=%s,proxima_data=%s,horario=%s,duracao_min=%s,antecedencia=%s,ativo=%s,
          atualizado_por=%s,atualizado_em=now(),ultimo_erro=NULL WHERE id=%s""",(*values,user["id"],pid))
    else:
        pid=db.execute("""INSERT INTO pcm.preventiva_plano(nome,descricao,setor_id,equipamento_id,modelo_id,prioridade,intervalo,unidade,
          data_base,proxima_data,horario,duracao_min,antecedencia,ativo,criado_por,atualizado_por)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",(*values,user["id"],user["id"])).fetchone()["id"]
    db.execute("DELETE FROM pcm.preventiva_tecnico WHERE plano_id=%s",(pid,))
    with db.cursor() as cur:cur.executemany("INSERT INTO pcm.preventiva_tecnico(plano_id,usuario_id) VALUES (%s,%s)",[(pid,i) for i in ids])
    db.execute("INSERT INTO pcm.preventiva_evento(plano_id,usuario_id,dados) VALUES (%s,%s,%s::jsonb)",
               (pid,user["id"],json.dumps({"acao":"EDICAO" if old else "CRIACAO","plano":body.model_dump(mode="json")})))
    return {"id":pid}

@router.post("/preventivas",status_code=201)
def criar_preventiva(body:PreventivaBody,user=Depends(authenticated)):
    exigir(user,"preventivas_ver");exigir(user,"preventivas_editar")
    with connect() as db:return preventiva_salvar(db,body,user)

@router.put("/preventivas/{pid}")
def editar_preventiva(pid:int,body:PreventivaBody,user=Depends(authenticated)):
    exigir(user,"preventivas_ver");exigir(user,"preventivas_editar")
    with connect() as db:return preventiva_salvar(db,body,user,pid)

@router.get("/preventivas/{pid}/historico")
def preventiva_historico(pid:int,user=Depends(authenticated)):
    exigir(user,"preventivas_ver")
    with connect() as db:
        return db.execute("""SELECT x.*,o.status,o.titulo,o.previsto_inicio,o.previsto_fim,o.fim_real,o.validado_em,
               m.nome AS modelo,m.versao AS versao
               FROM pcm.preventiva_ocorrencia x JOIN pcm.ordem_servico o ON o.id=x.os_id
               JOIN pcm.checklist_modelo m ON m.id=x.modelo_id WHERE x.plano_id=%s
               ORDER BY x.data_prevista DESC""",(pid,)).fetchall()

def preventiva_proxima(p):
    d=p["proxima_data"];n=p["intervalo"]
    if p["unidade"]=="DIAS":return d+timedelta(days=n)
    if p["unidade"]=="SEMANAS":return d+timedelta(weeks=n)
    month=d.year*12+d.month-1+n*(12 if p["unidade"]=="ANOS" else 1)
    y,m=divmod(month,12);m+=1
    return date(y,m,min(p["data_base"].day,calendar.monthrange(y,m)[1]))

def preventiva_gerar(ator=None):
    # Um lote limitado por rodada; cada ocorrencia tem transacao e chave unica.
    result={"geradas":[],"erros":[]}
    with connect() as db:
        ids=[r["id"] for r in db.execute("""SELECT id FROM pcm.preventiva_plano
          WHERE ativo AND proxima_data<= (now() AT TIME ZONE 'America/Sao_Paulo')::date+antecedencia ORDER BY proxima_data,id LIMIT 100""").fetchall()]
    for pid in ids:
        try:
            with connect() as db:
                p=db.execute("""SELECT * FROM pcm.preventiva_plano WHERE id=%s AND ativo
                  AND proxima_data<=(now() AT TIME ZONE 'America/Sao_Paulo')::date+antecedencia FOR UPDATE SKIP LOCKED""",(pid,)).fetchone()
                if not p:continue
                proxima=preventiva_proxima(p)
                if db.execute("SELECT 1 FROM pcm.preventiva_ocorrencia WHERE plano_id=%s AND data_prevista=%s",(pid,p["proxima_data"])).fetchone():
                    db.execute("UPDATE pcm.preventiva_plano SET proxima_data=%s,ultimo_erro=NULL WHERE id=%s",(proxima,pid))
                    continue
                validar_escopo(db,p["setor_id"],p["equipamento_id"])
                tech=preventiva_tecnicos(db,pid)
                if any(not t["ativo"] or t["perfil"]!="TECNICO" for t in tech):
                    raise HTTPException(422,"Plano possui tecnico inativo ou incompatível")
                user=ator or db.execute("SELECT id,nome,perfil FROM pcm.usuario WHERE ativo AND perfil='GESTOR' ORDER BY id LIMIT 1").fetchone()
                if not user:raise HTTPException(409,"Nenhum gestor ativo para registrar a geracao automatica")
                dates=db.execute("""SELECT (%s::date+%s::time) AT TIME ZONE 'America/Sao_Paulo' AS inicio""",(p["proxima_data"],p["horario"])).fetchone()
                start=dates["inicio"];end=start+timedelta(minutes=p["duracao_min"])
                row=db.execute("""INSERT INTO pcm.ordem_servico(titulo,descricao,equipamento_id,setor_id,natureza,prioridade,
                   status,previsto_inicio,previsto_fim,criado_por,atualizado_por)
                   VALUES (%s,%s,%s,%s,'PREVENTIVA',%s,'PROGRAMADA',%s,%s,%s,%s) RETURNING id""",
                   (p["nome"],p["descricao"] or p["nome"],p["equipamento_id"],p["setor_id"],p["prioridade"],start,end,user["id"],user["id"])).fetchone()
                oid=row["id"]
                os_salvar_responsaveis(db,oid,[(t["id"],"TECNICO") for t in tech])
                aplicar_modelo(db,oid,p["modelo_id"],user,p["setor_id"],p["equipamento_id"],"PREVENTIVA",fixado=True)
                db.execute("INSERT INTO pcm.preventiva_ocorrencia(plano_id,data_prevista,os_id,modelo_id,previsto_fim_original) VALUES (%s,%s,%s,%s,%s)",(pid,p["proxima_data"],oid,p["modelo_id"],end))
                os_evento(db,oid,user,"EDICAO",f"Geracao {'manual' if ator else 'automatica'} do plano preventivo #{pid}, vencimento {p['proxima_data']}")
                db.execute("UPDATE pcm.preventiva_plano SET proxima_data=%s,ultimo_erro=NULL WHERE id=%s",(proxima,pid))
            result["geradas"].append(oid)
        except Exception as exc:
            msg=str(exc.detail) if isinstance(exc,HTTPException) else "Falha ao gerar OS; consulte o log da API."
            if not isinstance(exc,HTTPException):logging.getLogger("pcm").exception("Preventiva %s",pid)
            with connect() as db:db.execute("UPDATE pcm.preventiva_plano SET ultimo_erro=%s WHERE id=%s",(msg,pid))
            result["erros"].append({"plano_id":pid,"erro":msg})
    return result

@router.post("/preventivas/gerar")
def gerar_preventivas(user=Depends(authenticated)):
    exigir(user,"preventivas_ver");exigir(user,"preventivas_gerar")
    return preventiva_gerar(user)

_preventiva_task=None
async def preventiva_loop():
    while True:
        try:await asyncio.to_thread(preventiva_gerar)
        except asyncio.CancelledError:raise
        except Exception:logging.getLogger("pcm").exception("Falha na rotina preventiva")
        await asyncio.sleep(300)

@router.on_event("startup")
async def preventiva_start():
    global _preventiva_task
    if _preventiva_task is None or _preventiva_task.done():
        _preventiva_task=asyncio.create_task(preventiva_loop())

@router.on_event("shutdown")
async def preventiva_stop():
    global _preventiva_task
    if _preventiva_task:
        _preventiva_task.cancel()
        try:await _preventiva_task
        except asyncio.CancelledError:pass
        _preventiva_task=None



# Materiais PCM. Escrita CPS restrita a solicitacoes, em conexao separada.
# A empresa pertence à necessidade, nunca ao login ou à OS.
def material_empresa(db,empresa):
    if not db.execute("""SELECT 1 FROM public.tempresa e WHERE e.codigo=%s
        AND EXISTS(SELECT 1 FROM public.tproduto p WHERE p.cod_empresa=e.codigo)""",(empresa,)).fetchone():
        raise HTTPException(422,"Empresa CPS invalida ou sem cadastro de materiais")
    return empresa

@router.get("/materiais/empresas")
def material_empresas(user=Depends(authenticated)):
    material_acesso(user)
    with cps_connect() as db:
        return db.execute("""SELECT e.codigo AS cod_empresa,e.nome,
          EXISTS(SELECT 1 FROM public.tgenerat g WHERE g.cod_empresa=e.codigo AND g.tabela='TSOL_MAT'||e.codigo::text) AS contador_cps
          FROM public.tempresa e WHERE EXISTS(SELECT 1 FROM public.tproduto p WHERE p.cod_empresa=e.codigo)
          ORDER BY e.codigo""").fetchall()

MAT_NIVEIS=[("cod_familia","familia"),("cod_grupo","grupo")]+[(f"cod_subgrupo{i}",f"subgrupo{i}") for i in range(1,8)]
MAT_COLUNAS=",".join("p."+c for pair in MAT_NIVEIS for c in pair)
MAT_BASE="""p.cod_empresa=%s AND COALESCE(p.inativo,0)=0"""

def material_acesso(user,key="materiais_ver"):
    exigir(user,"materiais_ver")
    exigir(user,key)

@router.get("/materiais/filtros")
def material_filtros(cod_empresa:int,user=Depends(authenticated)):
    material_acesso(user)
    with cps_connect() as db:
        material_empresa(db,cod_empresa)
        return db.execute("SELECT DISTINCT "+MAT_COLUNAS+" FROM public.tproduto p WHERE "+MAT_BASE,(cod_empresa,)).fetchall()

def material_catalog_sql():
    return """SELECT p.codigo AS cod_produto,p.codigo_interno AS cod_interno,p.nome AS descricao,
      p.unidade,p.unidade_compra,p.fator_unid_conversao,p.referencia,p.tipo_controle,p.controlar_estoque,
      """+MAT_COLUNAS+""",
      COALESCE(d.total,0) AS estoque,COALESCE(d.reservado,0) AS reservado,COALESCE(d.disponivel,0) AS disponivel,
      COALESCE(d.depositos,'[]'::jsonb) AS depositos
      FROM public.tproduto p LEFT JOIN LATERAL (
        SELECT sum(COALESCE(x.qtde_total,0)) AS total,sum(COALESCE(x.qtde_reservada,0)) AS reservado,
        sum(GREATEST(0,LEAST(COALESCE(x.qtde_disponivel,0),COALESCE(x.qtde_total,0)-COALESCE(x.qtde_reservada,0)))) AS disponivel,
        jsonb_agg(jsonb_build_object('codigo',x.cod_deposito,'nome',x.deposito,'total',x.qtde_total,'reservado',x.qtde_reservada,
          'disponivel',GREATEST(0,LEAST(COALESCE(x.qtde_disponivel,0),COALESCE(x.qtde_total,0)-COALESCE(x.qtde_reservada,0)))) ORDER BY x.cod_deposito) AS depositos
        FROM public.tproduto_deposito x WHERE x.cod_empresa=p.cod_empresa AND x.cod_produto=p.codigo AND x.cod_deposito=1
      ) d ON true WHERE """+MAT_BASE

@router.get("/materiais/catalogo")
def material_catalogo(cod_empresa:int,q:str="",familia:int|None=None,grupo:int|None=None,subgrupo1:int|None=None,subgrupo2:int|None=None,
 subgrupo3:int|None=None,subgrupo4:int|None=None,subgrupo5:int|None=None,subgrupo6:int|None=None,subgrupo7:int|None=None,
 disponivel:bool=False,offset:int=0,user=Depends(authenticated)):
    material_acesso(user)
    vals=[familia,grupo,subgrupo1,subgrupo2,subgrupo3,subgrupo4,subgrupo5,subgrupo6,subgrupo7]
    sql=material_catalog_sql()
    params=[cod_empresa]
    for (col,_),v in zip(MAT_NIVEIS,vals):
        if v is not None:sql+=" AND p."+col+"=%s";params.append(v)
    if q.strip():
        for word in q.strip()[:200].split()[:8]:
            sql+=" AND (COALESCE(p.codigo_interno,'') ILIKE %s OR COALESCE(p.nome,'') ILIKE %s OR COALESCE(p.referencia,'') ILIKE %s OR p.codigo::text=%s)"
            params.extend(["%"+word+"%"]*3+[word])
    if disponivel:sql+=" AND COALESCE(d.disponivel,0)>0"
    sql+=" ORDER BY p.nome,p.codigo LIMIT 101 OFFSET %s";params.append(max(0,min(offset,1000000)))
    with cps_connect() as db:
        material_empresa(db,cod_empresa)
        rows=db.execute(sql,params).fetchall()
    return {"itens":rows[:100],"mais":len(rows)>100}

def material_produto(empresa,pid):
    with cps_connect() as db:
        material_empresa(db,empresa)
        p=db.execute(material_catalog_sql()+" AND p.codigo=%s",(empresa,pid)).fetchone()
    if not p:raise HTTPException(422,"Produto inexistente ou inativo no CPS")
    return p

class MaterialBody(BaseModel):
    cod_empresa:int=Field(gt=0)
    tipo:Literal["MATERIAL","SERVICO"]="MATERIAL"
    cod_produto:int|None=None
    descricao:str=Field(default="",max_length=500)
    unidade:str=Field(default="UN",max_length=30)
    quantidade:Decimal=Field(gt=0,max_digits=18,decimal_places=6)
    destino:Literal["ESTOQUE","COMPRA"]="COMPRA"
    necessidade_em:date
    observacao:str|None=Field(default=None,max_length=2000)

class MaterialRevisao(BaseModel):
    acao:Literal["APROVAR","REJEITAR","CANCELAR"]
    quantidade:Decimal|None=Field(default=None,gt=0,max_digits=18,decimal_places=6)
    destino:Literal["ESTOQUE","COMPRA"]|None=None
    necessidade_em:date|None=None
    motivo:str|None=Field(default=None,max_length=2000)

def material_evento(db,mid,user,acao,dados):
    db.execute("INSERT INTO pcm.material_evento(necessidade_id,usuario_id,acao,dados) VALUES (%s,%s,%s,%s::jsonb)",
      (mid,user["id"],acao,json.dumps(dados,default=str,ensure_ascii=False)))

MAT_SELECT="""SELECT n.*,o.titulo AS os_titulo,o.status AS os_status,u.nome AS criado_nome,r.nome AS revisado_nome
 FROM pcm.material_necessidade n JOIN pcm.ordem_servico o ON o.id=n.os_id JOIN pcm.usuario u ON u.id=n.criado_por
 LEFT JOIN pcm.usuario r ON r.id=n.revisado_por"""

# Rastreio CPS somente leitura, pelo GUID da SC e empresa (nao pelo produto).
MAT_RASTREIO_SQL = """-- PCM | Compras vinculadas pelo campo TSOL_MAT.U_OS_MANUTENCAO.
-- Somente leitura. Sem depender de TOS ou de uma OS de producao.
-- Uma linha por item de solicitacao; cotacoes e OCs em listas JSON.
-- Para materiais, o rastreio e pelo GUID do item de solicitacao.
-- Para servicos, pelo codigo da solicitacao e codigo do item.
-- Nao atribuir o valor integral de uma OC compartilhada ao PCM.
WITH solicitacoes AS (
    SELECT s.cod_empresa, s.codigo AS cod_solicitacao,
           s.u_os_manutencao::bigint AS os_manutencao,
           s.solicitante, s.dt_solicitacao::date AS dt_solicitacao,
           s.dt_necessidade::date AS dt_necessidade,
           s.status AS status_solicitacao,
           COALESCE(s.cancelado,0) <> 0 AS solicitacao_cancelada
    FROM public.tsol_mat s
    WHERE s.u_os_manutencao = ANY(%s::double precision[])
      AND s.u_os_manutencao > 0
      AND s.u_os_manutencao <= 9007199254740991
      AND s.u_os_manutencao = trunc(s.u_os_manutencao)
), itens AS (
    SELECT s.cod_empresa,s.cod_solicitacao,
           'MATERIAL'::text AS tipo,
           m.item AS item,
           NULLIF(trim(m.guid_linha),'') AS guid_item,
           m.cod_interno::text AS cod_interno,
           m.produto::text AS descricao,
           m.unidade::text AS unidade,
           m.qtde AS qtde_solicitada,
           m.qtde_entregue AS qtde_entregue_solicitacao,
           m.situacao::text AS situacao_item,
           m.dt_necessidade::date AS dt_necessidade_item,
           m.dt_prevista_entrega::date AS dt_prevista_item,
           COALESCE(m.cancelado,0) <> 0 AS item_cancelado
    FROM solicitacoes s
    JOIN public.tsol_max m ON m.cod_empresa=s.cod_empresa AND m.cod_solicitacao=s.cod_solicitacao
    UNION ALL
    SELECT s.cod_empresa,s.cod_solicitacao,
           'SERVICO'::text,
           a.codigo,NULL::text,NULL::text,
           COALESCE(NULLIF(a.titulo_servico,''),NULLIF(a.sub_grupo_serv_ter,''),NULLIF(a.grupo_serv_ter,''),NULLIF(a.obs,''),'Servico')::text,
           a.unidade::text,a.qtde,NULL::double precision,
           a.situacao::text,a.dt_necessidade::date,NULL::date,
           COALESCE(a.cancelado,0) <> 0
    FROM solicitacoes s
    JOIN public.tsol_aux_serv a ON a.cod_empresa=s.cod_empresa AND a.cod_solicitacao=s.cod_solicitacao
)
SELECT s.*,i.tipo,i.item,i.guid_item,i.cod_interno,i.descricao,i.unidade,
       i.qtde_solicitada,i.qtde_entregue_solicitacao,i.situacao_item,
       i.dt_necessidade_item,i.dt_prevista_item,i.item_cancelado,
       COALESCE(c.cotacoes,'[]'::jsonb) AS cotacoes,
       COALESCE(o.ordens_compra,'[]'::jsonb) AS ordens_compra,
       CASE WHEN s.solicitacao_cancelada OR i.item_cancelado THEN 'CANCELADO'
            WHEN i.tipo IS NULL THEN 'SEM ITENS'
            WHEN i.tipo='MATERIAL' AND i.guid_item IS NULL THEN 'SEM CHAVE DE RASTREIO'
            WHEN o.qtd_oc_ativas > 0 THEN 'COM ORDEM DE COMPRA'
            WHEN c.qtd_cotacoes > 0 THEN 'COM COTACAO'
            ELSE 'SOLICITADO - SEM VINCULO DE COMPRA IDENTIFICADO'
       END AS etapa_rastreio
FROM solicitacoes s
LEFT JOIN itens i ON i.cod_empresa=s.cod_empresa AND i.cod_solicitacao=s.cod_solicitacao
LEFT JOIN LATERAL (
    SELECT count(*) AS qtd_cotacoes,
           jsonb_agg(to_jsonb(x) ORDER BY x.cod_cotacao) AS cotacoes
    FROM (
        SELECT DISTINCT h.codigo AS cod_cotacao,h.data::date AS dt_cotacao,
               h.status,h.fornecedor
        FROM public.tcot_aux_os v
        JOIN public.tcot_aux a ON a.cod_empresa=v.cod_empresa AND a.guid_linha=v.guid_pai
        JOIN public.tcotacao h ON h.cod_empresa=a.cod_empresa AND h.codigo=a.cod_cotacao
        WHERE i.tipo='MATERIAL' AND v.cod_empresa=i.cod_empresa
          AND v.guid_solicitacao=i.guid_item AND COALESCE(v.cancelado,0)=0
        UNION
        SELECT DISTINCT h.codigo,h.data::date,h.status,h.fornecedor
        FROM public.tcot_ser a
        JOIN public.tcotacao h ON h.cod_empresa=a.cod_empresa AND h.codigo=a.cod_cotacao
        WHERE i.tipo='SERVICO' AND a.cod_empresa=i.cod_empresa
          AND a.cod_solicitacao=i.cod_solicitacao AND a.cod_sol_serv_codigo=i.item
          AND COALESCE(a.cancelado,0)=0
    ) x
) c ON true
LEFT JOIN LATERAL (
    SELECT count(*) FILTER (WHERE NOT x.cancelado) AS qtd_oc_ativas,
           jsonb_agg(to_jsonb(x) ORDER BY x.cod_oc,x.chave_item_oc) AS ordens_compra
    FROM (
        SELECT h.codigo AS cod_oc,a.guid_linha::text AS chave_item_oc,
               h.data::date AS dt_oc,h.fornecedor,h.status AS status_oc,
               COALESCE(a.dt_prevista_entrega,h.dt_prevista_entrega)::date AS dt_prevista,
               sum(v.qtde) AS qtde_vinculada,
               sum(v.qtde_entregue) AS qtde_entregue_vinculada,
               a.qtde AS qtde_total_item_oc,a.total AS valor_total_item_oc,
               COALESCE(h.cancelado,0) <> 0 AS cancelado
        FROM public.tord_aux_os v
        JOIN public.tord_aux a ON a.cod_empresa=v.cod_empresa AND a.guid_linha=v.guid_pai
        JOIN public.tord_com h ON h.cod_empresa=a.cod_empresa AND h.codigo=a.cod_ord_compra
        WHERE i.tipo='MATERIAL' AND v.cod_empresa=i.cod_empresa
          AND v.guid_solicitacao=i.guid_item AND COALESCE(v.cancelado,0)=0
        GROUP BY h.codigo,a.guid_linha,h.data,h.fornecedor,h.status,
                 a.dt_prevista_entrega,h.dt_prevista_entrega,a.qtde,a.total,h.cancelado
        UNION ALL
        SELECT h.codigo,a.aut_::text,h.data::date,h.fornecedor,h.status,
               COALESCE(a.dt_prevista_entrega,h.dt_prevista_entrega)::date,
               a.qtde,a.qtde_entregue,a.qtde,a.vl_total,
               COALESCE(h.cancelado,0) <> 0 OR COALESCE(a.cancelado,0) <> 0
        FROM public.tord_serv a
        JOIN public.tord_com h ON h.cod_empresa=a.cod_empresa AND h.codigo=a.cod_ordem_compra
        WHERE i.tipo='SERVICO' AND a.cod_empresa=i.cod_empresa
          AND a.cod_solicitacao=i.cod_solicitacao AND a.cod_sol_serv_codigo=i.item
    ) x
) o ON true
ORDER BY s.os_manutencao,s.cod_empresa,s.cod_solicitacao,i.tipo,i.item;"""

def material_rastreio(db,os_ids):
    if not os_ids:return []
    rows=db.execute(MAT_RASTREIO_SQL,([float(i) for i in sorted(set(os_ids))],)).fetchall()
    for x in rows:
        # Manter contrato dos campos usados pela tela anterior.
        x.update(solicitacao=x["cod_solicitacao"],status=x["status_solicitacao"],
            situacao=x["situacao_item"],qtde=x["qtde_solicitada"],
            qtde_entregue=x["qtde_entregue_solicitacao"],guid_linha=x["guid_item"],
            dt_prevista_entrega=x["dt_prevista_item"],cancelado=x["solicitacao_cancelada"] or x["item_cancelado"])
        solicitada=x["qtde_solicitada"]
        entregue=x["qtde_entregue_solicitacao"]
        # Quantidade entregue da SC; nao confundir recebimento de OC compartilhada.
        if x["cancelado"]:x["etapa_rastreio"]="CANCELADO"
        elif solicitada is not None and solicitada>0 and entregue is not None and entregue>=solicitada:
            x["etapa_rastreio"]="RECEBIDO"
        elif entregue is not None and entregue>0:x["etapa_rastreio"]="RECEBIDO PARCIAL"
    return rows

def material_enriquecer_necessidades(rows):
    enviadas=[n for n in rows if n["status"]=="ENVIADA_CPS" and n["cps_solicitacao"] is not None]
    if not enviadas:return rows
    try:
        with cps_connect() as db:rastreio=material_rastreio(db,[n["os_id"] for n in enviadas])
        lookup={}
        for x in rastreio:
            if x["guid_item"]:
                k=(x["os_manutencao"],x["cod_empresa"],x["cod_solicitacao"],x["guid_item"].strip().upper())
                lookup.setdefault(k,[]).append(x)
        for n in enviadas:
            guid=uuid.UUID(str(n["integracao_id"])).hex.upper()[:15]
            matches=lookup.get((n["os_id"],n["cod_empresa"],n["cps_solicitacao"],guid),[])
            if len(matches)==1:n["rastreio_cps"]=matches[0]
            else:n["rastreio_erro"]="Item da SC nao localizado de forma unica no CPS."
    except Exception:
        logging.getLogger("pcm").exception("Falha na consulta de rastreio CPS")
        for n in enviadas:n["rastreio_erro"]="Nao foi possivel consultar o andamento no CPS. Atualize a tela."
    return rows

@router.get("/materiais/necessidades")
def material_necessidades(os_id:int|None=None,user=Depends(authenticated)):
    material_acesso(user);exigir(user,"os_ver")
    with connect() as db:
        if os_id is not None:os_acesso(db,os_id,user)
        rows=db.execute(MAT_SELECT+"""
            WHERE (%s::bigint IS NULL OR n.os_id=%s) AND
             (%s OR (%s='LIDER' AND o.criado_por=%s) OR (%s='TECNICO' AND EXISTS(
             SELECT 1 FROM pcm.os_responsavel x WHERE x.os_id=o.id AND x.usuario_id=%s AND x.papel='TECNICO')))
            ORDER BY CASE WHEN n.status='PENDENTE' THEN 0 ELSE 1 END,n.id DESC
        """,(os_id,os_id,pode(user,"os_todas"),user["perfil"],user["id"],user["perfil"],user["id"])).fetchall()
    rows=material_enriquecer_necessidades(rows)
    if not pode(user,"os_custo_realizado_ver"):
        for n in rows:
            if n.get("rastreio_cps"):material_oc_ocultar_valores([n["rastreio_cps"]])
    return rows

@router.post("/os/{os_id}/materiais",status_code=201)
def material_criar(os_id:int,body:MaterialBody,user=Depends(authenticated)):
    material_acesso(user,"materiais_solicitar");exigir(user,"os_ver")
    with connect() as db:
        o=os_acesso(db,os_id,user,True);os_editar_aberta(o)
        if o["status"]=="AGUARDANDO_VALIDACAO":raise HTTPException(409,"OS aguardando validacao")
        if body.tipo=="SERVICO" and body.cod_produto is not None:raise HTTPException(422,"Servico nao pode ser vinculado a produto")
        with cps_connect() as cps:material_empresa(cps,body.cod_empresa)
        p=material_produto(body.cod_empresa,body.cod_produto) if body.cod_produto is not None else None
        desc=(p["descricao"] if p else body.descricao).strip()
        unidade=(p["unidade"] if p else body.unidade) or "UN"
        if not desc:raise HTTPException(422,"Informe descricao")
        if body.destino=="ESTOQUE":
            if not p or body.tipo!="MATERIAL":raise HTTPException(422,"Selecione produto cadastrado")
            if body.quantidade>Decimal(str(p["disponivel"])):raise HTTPException(409,"Quantidade maior que estoque disponivel. Divida em retirada e compra.")
        row=db.execute("""INSERT INTO pcm.material_necessidade(os_id,cod_empresa,tipo,cod_produto,cod_interno,descricao,unidade,quantidade,destino,
          necessidade_em,observacao,criado_por) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
          (os_id,body.cod_empresa,body.tipo,body.cod_produto,p["cod_interno"] if p else None,desc,unidade,body.quantidade,body.destino,body.necessidade_em,
          body.observacao,user["id"])).fetchone()
        material_evento(db,row["id"],user,"CRIACAO",body.model_dump(mode="json"))
        os_evento(db,os_id,user,"EDICAO",f"Necessidade #{row['id']} (empresa {body.cod_empresa}): {body.quantidade} {unidade} - {desc} ({body.destino})")
        return row


CPS_COMPRAS_CONFIG=BASE / "cps_compras_config.local.json"

def cps_compras_connect():
    if not CPS_COMPRAS_CONFIG.exists():
        raise HTTPException(503,"Integracao de compras CPS nao configurada")
    cfg=json.loads(CPS_COMPRAS_CONFIG.read_text(encoding="utf-8"))
    if cfg.pop("habilitado",False) is not True or not cfg.get("dbname") or cfg["dbname"].lower()=="pstec_pcm":
        raise HTTPException(503,"Integracao de compras desabilitada ou banco invalido")
    original=json.loads(CPS_CONFIG.read_text(encoding="utf-8"))
    if any(str(cfg.get(k))!=str(original.get(k)) for k in ("host","port","dbname")):
        raise HTTPException(503,"Banco de compras diferente do CPS de consulta")
    return psycopg.connect(**cfg,row_factory=dict_row,connect_timeout=5,
        options="-c statement_timeout=25000 -c lock_timeout=5000 -c search_path=public")

def setup_cps_compras():
    original=json.loads(CPS_CONFIG.read_text(encoding="utf-8"))
    cfg={k:original[k] for k in ("host","port","dbname")}
    cfg["user"]=input("Usuario PostgreSQL para gravar solicitacoes CPS: ").strip()
    cfg["password"]=getpass.getpass("Senha PostgreSQL: ")
    with psycopg.connect(**cfg,row_factory=dict_row,connect_timeout=5) as db:
        rows=db.execute("SELECT cod_empresa,tabela,valor FROM public.tgenerat WHERE tabela=\'TSOL_MAT\'||cod_empresa::text ORDER BY cod_empresa").fetchall()
        if not rows:raise RuntimeError("Nenhum contador TSOL_MAT por empresa localizado")
        db.execute("SELECT u_os_manutencao FROM public.tsol_mat LIMIT 0")
        db.execute("SELECT guid_linha,obs FROM public.tsol_max LIMIT 0")
        for table,priv in (("public.tgenerat","UPDATE"),("public.tsol_mat","INSERT"),("public.tsol_max","INSERT"),("public.tsol_max","UPDATE")):
            if not db.execute("SELECT has_table_privilege(current_user,%s,%s) AS ok",(table,priv)).fetchone()["ok"]:
                raise RuntimeError("Permissao ausente: "+table+" "+priv)
        for row in rows:print("Empresa",row["cod_empresa"],row["tabela"],"contador:",row["valor"])
    cfg["habilitado"]=input("Habilitar gravacao de solicitacoes? Digite SIM: ").strip()=="SIM"
    CPS_COMPRAS_CONFIG.write_text(json.dumps(cfg,indent=2),encoding="utf-8")
    print("Integracao habilitada." if cfg["habilitado"] else "Integracao desabilitada.")

class CPSNaoGravado(Exception):
    """Falha antes de solicitar COMMIT; a transacao CPS nao foi confirmada."""
    def __init__(self,original):
        self.original=original
        super().__init__(str(original))

def cps_criar_solicitacao(n,qty,dt,user,solicitante,prioridade,somente_recuperar=False):
    # Se o COMMIT falhar, nao presumir rollback: recuperar a SC pela chave nativa.
    executado=False
    try:
        with cps_compras_connect() as db:
            codigo=cps_criar_solicitacao_tx(db,n,qty,dt,user,solicitante,prioridade,somente_recuperar)
            executado=True
        return codigo
    except Exception as exc:
        if not executado:
            raise CPSNaoGravado(exc) from exc
        raise

def cps_criar_solicitacao_tx(db,n,qty,dt,user,solicitante,prioridade,somente_recuperar):
    key=n["integracao_id"];empresa=n["cod_empresa"];contador="TSOL_MAT"+str(empresa)
    # Mesma chave a cada tentativa, no GUID nativo de 15 caracteres.
    # O UUID completo na observacao nativa distingue eventual colisao.
    guid=uuid.UUID(str(key)).hex.upper()[:15]
    marker=f"[PCM:{key}]"
    material_empresa(db,empresa)
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",("pcm-sc:"+str(key),))
    matches=db.execute("""SELECT m.cod_solicitacao,m.cod_produto,m.guid_linha,m.obs,s.u_os_manutencao
      FROM public.tsol_max m LEFT JOIN public.tsol_mat s
       ON s.cod_empresa=m.cod_empresa AND s.codigo=m.cod_solicitacao
      WHERE m.cod_empresa=%s AND m.guid_linha=%s""",(empresa,guid)).fetchall()
    if not matches and somente_recuperar:
        matches=db.execute("""SELECT m.cod_solicitacao,m.cod_produto,m.guid_linha,m.obs,s.u_os_manutencao
          FROM public.tsol_mat s JOIN public.tsol_max m
           ON m.cod_empresa=s.cod_empresa AND m.cod_solicitacao=s.codigo
          WHERE s.cod_empresa=%s AND s.u_os_manutencao=%s AND left(COALESCE(m.obs,''),%s)=%s""",
          (empresa,n["os_id"],len(marker),marker)).fetchall()
    if matches:
        if len(matches)!=1 or not (matches[0]["obs"] or "").startswith(marker) or matches[0]["u_os_manutencao"]!=n["os_id"] or matches[0]["cod_produto"]!=n["cod_produto"]:
            raise HTTPException(409,"Identificacao da SC conflitante. Conferir no CPS; nenhuma nova SC foi criada.")
        return matches[0]["cod_solicitacao"]
    if somente_recuperar:
        raise HTTPException(409,"Envio anterior sem confirmacao e SC nao localizada pelo identificador. Conferir no CPS antes de qualquer nova solicitacao.")
    if n["tipo"]!="MATERIAL" or not n["cod_produto"]:
        raise HTTPException(422,"Geracao automatica ainda restrita a material cadastrado. Servico ou material sem cadastro exige validacao da regra CPS.")
    p=db.execute("""SELECT * FROM public.tproduto WHERE cod_empresa=%s AND codigo=%s AND COALESCE(inativo,0)=0 FOR SHARE""",(empresa,n["cod_produto"])).fetchone()
    if not p:raise HTTPException(422,"Material inativo ou inexistente")
    un=(p["unidade"] or "").strip()
    uc=(p["unidade_compra"] or un).strip()
    fator=Decimal(str(p["fator_unid_conversao"] or 1))
    if not un or un!=uc or fator!=1 or (p["cod_formato_mat"] or 0)!=0:
        raise HTTPException(422,"Conversao de unidade ou formato especial ainda nao homologado")
    if n["unidade"]!=un:
        raise HTTPException(409,"Unidade alterada no CPS; revise a necessidade")
    # TIPO_ITEM é opcional na estrutura nativa de TPRODUTO e TSOL_MAX.
    # Preservar NULL/vazio ou o código cadastrado, sem atribuir classificação fiscal fictícia.
    faltantes=[campo.upper() for campo in ("codigo_interno","nome") if not str(p[campo] or "").strip()]
    if faltantes:
        raise HTTPException(422,f"Produto {n['cod_produto']} (empresa {empresa}): campos CPS sem preenchimento: "+", ".join(faltantes))
    counter=db.execute("SELECT valor FROM public.tgenerat WHERE cod_empresa=%s AND tabela=%s FOR UPDATE",(empresa,contador)).fetchone()
    if not counter or counter["valor"] is None:
        raise HTTPException(409,"Contador nativo "+contador+" ausente")
    last=db.execute("SELECT COALESCE(max(codigo),0) AS codigo FROM public.tsol_mat WHERE cod_empresa=%s",(empresa,)).fetchone()["codigo"]
    if counter["valor"]<last:
        raise HTTPException(409,"Contador CPS inferior a ultima SC; corrija no ERP antes de prosseguir")
    codigo=db.execute("UPDATE public.tgenerat SET valor=valor+1 WHERE cod_empresa=%s AND tabela=%s RETURNING valor",(empresa,contador)).fetchone()["valor"]
    status=db.execute("SELECT nome FROM public.tsta_sol WHERE cod_empresa=%s AND codigo=10",(empresa,)).fetchone()
    if not status or not status["nome"]:raise HTTPException(409,"Status inicial 10 ausente no CPS")
    sol=("PCM "+solicitante)[:60];usuario=("PCM "+user["nome"])[:30]
    obs=f"PCM OS #{n['os_id']} | Necessidade #{n['id']} | Solicitante: {solicitante} | Aprovado por: {user['nome']}"
    if n.get("observacao"):obs+=" | "+n["observacao"]
    db.execute("""INSERT INTO public.tsol_mat(cod_empresa,codigo,solicitante,dt_solicitacao,dt_necessidade,
      cod_status,status,cod_solicitacao,cancelado,em_alteracao,exportado,u_os_manutencao,obs)
      VALUES (%s,%s,%s,(now() AT TIME ZONE 'America/Sao_Paulo')::date,%s,10,%s,0,0,0,0,%s,%s)""",
      (empresa,codigo,sol,dt,status["nome"],n["os_id"],obs.encode("utf-8")))
    fields={"cod_empresa":empresa,"cod_solicitacao":codigo,"guid_linha":guid,
      "cod_produto":p["codigo"],"cod_interno":p["codigo_interno"],"produto":p["nome"],
      "qtde":qty,"qtde_compra":qty,"unidade":uc,"unidade_est":un,"fator_unid_conversao":1,
      "situacao":"PENDENTE","pioridade":prioridade,"usuario":usuario,"solicitante":"",
      "cod_deposito":1,"dt_necessidade":dt,"cancelado":0,"gerado_cotacao":0,"gerado_cot_parc":0,
      "qtde_comprometida":0,"qtde_entregue":0,"qtde_entregue_compromet":0,"tem_rastr_cancelado":0,
      "tipo_item":p["tipo_item"],"tipo_controle":p["tipo_controle"],"metodo_repo_producao":p["metodo_reposicao"] or 0,
      "cod_formato_mat":0,"tipo_qtde":0,"qtde_formato":1,"d1":0,"d2":0,"d3":0,"d4":0,"d5":0,
      "peso_especifico":p["peso_especifico"] or 0,"codigo_na_fabrica":p["codigo_na_fabrica"] or "",
      "referencia":p["referencia"] or "","cod_fabricante":p["cod_fabricante"] or 0,"fabricante":p["fabricante"] or "",
      "cod_classificacao_fiscal":p["cod_classificacao_fiscal"] or "","classificacao_fiscal":p["classificacao_fiscal"] or "",
      "info_adicional_compra":p["info_adicional_compra"] or "","obs":(marker+" "+obs)[:1998]}
    db.execute("INSERT INTO public.tsol_max("+",".join(fields)+",dt_solicitacao) VALUES ("+
        ",".join(["%s"]*len(fields))+",(now() AT TIME ZONE 'America/Sao_Paulo')::date)",tuple(fields.values()))
    return codigo


def material_enviar_cps(mid,user):
    # Lock de sessao PCM permanece apos o commit da marca de tentativa.
    # Somente uma chamada por necessidade pode iniciar a gravacao.
    try:
        with connect() as db:
            if not db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS ok",("pcm-envio-sc:"+str(mid),)).fetchone()["ok"]:
                return {"id":mid,"status":"APROVADA_PENDENTE_CPS","erro":"Envio em andamento; atualize a tela"}
            n=db.execute("SELECT * FROM pcm.material_necessidade WHERE id=%s FOR UPDATE",(mid,)).fetchone()
            if not n:raise HTTPException(404,"Necessidade nao encontrada")
            o=os_acesso(db,n["os_id"],user)
            if n["status"]=="ENVIADA_CPS":return {"id":mid,"status":n["status"],"cod_empresa":n["cod_empresa"],"cps_solicitacao":n["cps_solicitacao"]}
            if n["status"]!="APROVADA_PENDENTE_CPS" or n["destino"]!="COMPRA":
                raise HTTPException(409,"Necessidade nao aprovada para compra")
            solicitante=db.execute("SELECT nome FROM pcm.usuario WHERE id=%s",(n["criado_por"],)).fetchone()["nome"]
            recuperar=n["integracao_tentativa_em"] is not None
            db.execute("UPDATE pcm.material_necessidade SET integracao_tentativa_em=COALESCE(integracao_tentativa_em,now()) WHERE id=%s",(mid,))
            db.commit()
            try:
                codigo=cps_criar_solicitacao(n,n["quantidade"],n["necessidade_em"],user,solicitante,o["prioridade"],somente_recuperar=recuperar)
            except Exception as exc:
                original=exc.original if isinstance(exc,CPSNaoGravado) else exc
                msg=str(original.detail) if isinstance(original,HTTPException) else "Falha na integracao CPS. Consulte o log da API."
                if not isinstance(original,HTTPException):logging.getLogger("pcm").exception("Envio CPS necessidade %s",mid)
                if isinstance(exc,CPSNaoGravado) and not recuperar:
                    db.execute("UPDATE pcm.material_necessidade SET integracao_erro=%s,integracao_tentativa_em=NULL WHERE id=%s",(msg,mid))
                else:
                    db.execute("UPDATE pcm.material_necessidade SET integracao_erro=%s WHERE id=%s",(msg,mid))
                return {"id":mid,"status":"APROVADA_PENDENTE_CPS","erro":msg}
            db.execute("UPDATE pcm.material_necessidade SET status='ENVIADA_CPS',cps_solicitacao=%s,integracao_erro=NULL WHERE id=%s",(codigo,mid))
            material_evento(db,mid,user,"ENVIADA_CPS",{"solicitacao":codigo})
            os_evento(db,n["os_id"],user,"EDICAO",f"Necessidade #{mid}: SC CPS #{codigo} gerada (empresa {n['cod_empresa']})")
            return {"id":mid,"status":"ENVIADA_CPS","cod_empresa":n["cod_empresa"],"cps_solicitacao":codigo}
    except HTTPException:
        raise
    except Exception:
        logging.getLogger("pcm").exception("Falha PCM ao reconciliar necessidade %s",mid)
        # Se houve commit no CPS, a marca persistida obriga a reconciliacao,
        # nunca uma segunda gravacao automatica.
        return {"id":mid,"status":"APROVADA_PENDENTE_CPS","erro":"Falha ao confirmar envio no PCM. Atualize e tente reconciliar o envio."}

@router.post("/materiais/necessidades/{mid}/enviar-cps")
def material_reenviar(mid:int,user=Depends(authenticated)):
    material_acesso(user,"materiais_aprovar");exigir(user,"os_ver")
    with connect() as db:
        n=db.execute("SELECT os_id FROM pcm.material_necessidade WHERE id=%s",(mid,)).fetchone()
        if not n:raise HTTPException(404,"Necessidade nao encontrada")
        os_acesso(db,n["os_id"],user)
    return material_enviar_cps(mid,user)


@router.post("/materiais/necessidades/{mid}/excluir-falha")
def material_excluir_falha(mid:int,user=Depends(authenticated)):
    material_acesso(user,"materiais_aprovar");exigir(user,"os_ver")
    with connect() as db:
        # Mesmo lock usado pelo envio: nao excluir durante uma gravacao CPS.
        n=db.execute("SELECT os_id FROM pcm.material_necessidade WHERE id=%s",(mid,)).fetchone()
        if not n:raise HTTPException(404,"Necessidade nao encontrada")
        os_acesso(db,n["os_id"],user)
        if not db.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS ok",("pcm-envio-sc:"+str(mid),)).fetchone()["ok"]:
            raise HTTPException(409,"Envio em andamento. Atualize a tela.")
        n=db.execute("SELECT * FROM pcm.material_necessidade WHERE id=%s FOR UPDATE",(mid,)).fetchone()
        if not n:raise HTTPException(404,"Necessidade nao encontrada")
        if n["status"]!="APROVADA_PENDENTE_CPS" or n["destino"]!="COMPRA" or not n["integracao_erro"] or n["cps_solicitacao"] is not None:
            raise HTTPException(409,"Somente pendencias de compra com erro e sem SC podem ser excluidas")
        if n["integracao_tentativa_em"] is not None:
            raise HTTPException(409,"Envio anterior sem confirmacao. Reconcilie a SC antes de excluir.")
        # Conferencia somente leitura no CPS, por empresa e identificador nativo.
        key=n["integracao_id"];guid=uuid.UUID(str(key)).hex.upper()[:15];marker=f"[PCM:{key}]"
        try:
            with cps_connect() as cps:
                found=cps.execute("""SELECT 1 FROM public.tsol_max
                    WHERE cod_empresa=%s AND (upper(trim(guid_linha))=%s OR left(COALESCE(obs,''),%s)=%s)
                    LIMIT 1""",(n["cod_empresa"],guid,len(marker),marker)).fetchone()
        except Exception:
            logging.getLogger("pcm").exception("Falha na conferencia CPS da necessidade %s",mid)
            raise HTTPException(503,"Nao foi possivel confirmar ausencia de SC no CPS. Nenhum registro excluido.")
        if found:raise HTTPException(409,"Existe item de SC no CPS para esta necessidade. Reconcilie antes de excluir.")
        motivo="Excluida do PCM apos falha de integracao"
        db.execute("""UPDATE pcm.material_necessidade SET status='CANCELADA',
            revisado_por=%s,revisado_em=now(),motivo=%s WHERE id=%s""",(user["id"],motivo,mid))
        material_evento(db,mid,user,"EXCLUSAO_FALHA",{"anterior":n,"status":"CANCELADA","motivo":motivo})
        os_evento(db,n["os_id"],user,"EDICAO",f"Necessidade #{mid} excluida do acompanhamento apos falha de integracao. Nenhuma SC localizada no CPS. Erro: {n['integracao_erro']}")
        return {"id":mid,"status":"CANCELADA"}

@router.patch("/materiais/necessidades/{mid}")
def material_revisar(mid:int,body:MaterialRevisao,user=Depends(authenticated)):
    material_acesso(user);exigir(user,"os_ver")
    if body.acao!="CANCELAR":exigir(user,"materiais_aprovar")
    with connect() as db:
        n=db.execute("SELECT * FROM pcm.material_necessidade WHERE id=%s",(mid,)).fetchone()
        if not n:raise HTTPException(404,"Necessidade nao encontrada")
        o=os_acesso(db,n["os_id"],user,True);os_editar_aberta(o)
        n=db.execute("SELECT * FROM pcm.material_necessidade WHERE id=%s FOR UPDATE",(mid,)).fetchone()
        if n["status"]!="PENDENTE":raise HTTPException(409,"Necessidade ja revisada")
        if body.acao=="CANCELAR" and not (pode(user,"materiais_aprovar") or n["criado_por"]==user["id"] and pode(user,"materiais_solicitar")):raise HTTPException(403,"Sem permissao")
        qty=body.quantidade if body.quantidade is not None else n["quantidade"]
        destino=body.destino or n["destino"];dt=body.necessidade_em or n["necessidade_em"]
        motivo=(body.motivo or "").strip() or None
        if body.acao=="APROVAR":
            if destino=="ESTOQUE":
                if not n["cod_produto"] or n["tipo"]!="MATERIAL":raise HTTPException(422,"Retirada exige material cadastrado")
                p=material_produto(n["cod_empresa"],n["cod_produto"])
                if qty>Decimal(str(p["disponivel"])):raise HTTPException(409,"Estoque disponivel insuficiente")
                st="AGUARDANDO_ALMOXARIFADO"
            else:st="APROVADA_PENDENTE_CPS"
        else:
            if not motivo:raise HTTPException(422,"Informe o motivo")
            st="REJEITADA" if body.acao=="REJEITAR" else "CANCELADA"
            qty=n["quantidade"];destino=n["destino"];dt=n["necessidade_em"]
        db.execute("""UPDATE pcm.material_necessidade SET quantidade=%s,destino=%s,necessidade_em=%s,status=%s,
          revisado_por=%s,revisado_em=now(),motivo=%s WHERE id=%s""",(qty,destino,dt,st,user["id"],motivo,mid))
        material_evento(db,mid,user,body.acao,{"anterior":n,"status":st,"quantidade":qty,"destino":destino,"necessidade_em":dt,"motivo":motivo})
        os_evento(db,n["os_id"],user,"EDICAO",f"Necessidade #{mid}: {st} - {qty} {n['unidade']} {n['descricao']}"+(f" | {motivo}" if motivo else ""))
    if st=="APROVADA_PENDENTE_CPS":return material_enviar_cps(mid,user)
    return {"id":mid,"status":st}

def material_oc_ocultar_valores(rows):
    for x in rows:
        for oc in x.get("ordens_compra") or []:
            oc.pop("valor_total_item_oc",None)

@router.get("/os/{os_id}/custos")
def os_custos(os_id:int,user=Depends(authenticated)):
    exigir_os(user,"os_custo_realizado_ver")
    with connect() as db:os_acesso(db,os_id,user)
    # Valor acumulado das quantidades recebidas e vinculadas, ao preco da OC.
    # Nao e valor fiscal da NF; nao somar o total de uma OC compartilhada.
    with cps_connect() as db:rows=material_rastreio(db,[os_id])
    total=Decimal("0");incompleto=0
    for x in rows:
        if x["cancelado"]:continue
        item_incompleto=False;recebido_vinculado=Decimal("0")
        for oc in x.get("ordens_compra") or []:
            if oc.get("cancelado"):continue
            q=oc.get("qtde_entregue_vinculada")
            if q is None:
                item_incompleto=True;continue
            q=Decimal(str(q))
            if q<=0:continue
            qtd=oc.get("qtde_total_item_oc");valor=oc.get("valor_total_item_oc")
            if qtd is None or Decimal(str(qtd))<=0 or valor is None:
                item_incompleto=True;continue
            total+=q*Decimal(str(valor))/Decimal(str(qtd))
            recebido_vinculado+=q
        entregue=x.get("qtde_entregue")
        if entregue is not None and Decimal(str(entregue))>recebido_vinculado:
            item_incompleto=True
        if item_incompleto:incompleto+=1
    return {"custo_realizado_compras":total.quantize(Decimal("0.01")),"itens_incompletos":incompleto}

@router.get("/os/{os_id}/materiais/cps")
def material_cps(os_id:int,user=Depends(authenticated)):
    material_acesso(user);exigir(user,"os_ver")
    with connect() as db:os_acesso(db,os_id,user)
    with cps_connect() as db:
        sc=material_rastreio(db,[os_id])
        saidas=db.execute("""SELECT e.cod_empresa,e.codigo AS saida,e.data,e.dt_efetiva,e.estoque_baixado,e.funcionario_retirou,
          i.cod_produto,i.cod_interno,i.descricao,i.unidade,i.qtde,i.cod_deposito,i.vl_custo_unitario,i.vl_custo_total
          FROM public.tsaida_e e JOIN public.tsaidaax i ON i.cod_empresa=e.cod_empresa AND i.cod_rel=e.codigo
          WHERE e.u_os_manutencao=%s ORDER BY e.cod_empresa,e.codigo DESC,i.cod_interno""",(os_id,)).fetchall()
    if not pode(user,"os_custo_realizado_ver"):
        material_oc_ocultar_valores(sc)
        for x in saidas:
            x.pop("vl_custo_unitario",None);x.pop("vl_custo_total",None)
    return {"solicitacoes":sc,"saidas":saidas}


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
    parser.add_argument("action",choices=["setup","change-password","setup-cps","setup-cps-compras"])
    args=parser.parse_args()
    if args.action=="setup":
        setup()
    elif args.action=="setup-cps":
        setup_cps()
    elif args.action=="setup-cps-compras":
        setup_cps_compras()
    else:
        change_password()
