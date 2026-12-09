-- PCM | Autenticacao independente. Executar apenas em pstec_pcm.
BEGIN;
DO $$
BEGIN
 IF current_database() <> 'pstec_pcm' THEN
  RAISE EXCEPTION 'Banco incorreto: %', current_database();
 END IF;
END $$;
CREATE TABLE IF NOT EXISTS pcm.sessao (
 token_hash text PRIMARY KEY,
 usuario_id bigint NOT NULL REFERENCES pcm.usuario(id) ON DELETE CASCADE,
 criado_em timestamptz NOT NULL DEFAULT now(),
 expira_em timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS sessao_usuario_idx ON pcm.sessao(usuario_id);
CREATE INDEX IF NOT EXISTS sessao_expira_idx ON pcm.sessao(expira_em);
CREATE TABLE IF NOT EXISTS pcm.login_tentativa (
 chave text PRIMARY KEY,
 tentativas integer NOT NULL DEFAULT 0,
 janela_inicio timestamptz NOT NULL DEFAULT now()
);
COMMIT;
