import json
import re
import pandas as pd
from sqlalchemy import create_engine, text
import os

# ==============================================================================
# CONFIG & PATHS
# ==============================================================================
DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5433/benchflex_dw"
engine = create_engine(DATABASE_URL)
JSON_DIR = os.path.dirname(os.path.abspath(__file__))

# ==============================================================================
# ENGINE DE PARSE
# ==============================================================================
def fix_and_load_json(filename):
    filepath = os.path.join(JSON_DIR, filename)
    if not os.path.exists(filepath):
        print(f"⚠️  Arquivo {filename} não encontrado.")
        return []

    print(f"🔧 Carregando {filename}...")

    try:
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read().strip()
        except UnicodeDecodeError:
            with open(filepath, 'r', encoding='latin-1') as f:
                content = f.read().strip()

        if not content:
            return []

        # Remove vírgula inicial que o exportador inclui antes de "items"
        if content.startswith(','):
            content = content[1:]

        # Localiza o início real do JSON
        start_idx = re.search(r'[\[\{]', content)
        if not start_idx:
            return []
        content = content[start_idx.start():]

        # Corrige vírgula como separador decimal BR (ex: 0,468 → 0.468)
        # Só substitui quando ambos os lados são dígitos (não afeta separadores de campo)
        content = re.sub(r'(?<=\d),(?=\d)', '.', content)

        decoder = json.JSONDecoder()
        data, _ = decoder.raw_decode(content)

        if isinstance(data, dict) and "items" in data:
            return data["items"]

        return data

    except Exception as e:
        print(f"❌ Erro crítico no parse de {filename}: {e}")
        return []

# ==============================================================================
# LOADERS
# ==============================================================================

def load_insumo():
    """
    Campos no JSON: op, recurso, produto, insumo, quantidade, lote,
                    data_hora, usuario, peso, etapa
    Campos na tabela: sequencial, op, recurso, produto, insumo, quantidade,
                      lote, data_hora, peso, situacao, etapa, tipo, insumo_1, tipo_1
    Observações:
    - Não há sequencial, situacao, tipo, insumo_1, tipo_1 no JSON — serão None/NaN
    - data_hora formato: "DD/MM/YYYY HH:MM"
    """
    items = fix_and_load_json("pcpapinsumo.json")
    if not items:
        return 0

    df = pd.DataFrame(items)
    df['data_hora'] = pd.to_datetime(df.get('data_hora'), format='%d/%m/%Y %H:%M', errors='coerce')

    for col in ['quantidade', 'peso']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

    cols = ['sequencial', 'op', 'recurso', 'produto', 'insumo', 'quantidade',
            'lote', 'data_hora', 'peso', 'situacao', 'etapa', 'tipo', 'insumo_1', 'tipo_1']

    df[[c for c in cols if c in df.columns]].to_sql(
        'pcpapinsumo', engine, if_exists='append', index=False, chunksize=1000)
    return len(df)


def load_producao():
    """
    Campos no JSON: empresa, sequencial, op, recurso, quantidade, produto,
                    data_hora_ini, data_hora_fim, usuario, peso, etapa, versao, unidade
    Campos na tabela: op, recurso, produto, data_hora_ini, data_hora_fim,
                      quantidade, peso, situacao
    Observações:
    - data_hora_ini/fim formato: "DD/MM/YYYY HH:MM"  (NÃO é 'inicio'/'fim')
    - situacao não existe no JSON — força 'F' (Finalizado)
    """
    items = fix_and_load_json("pcpapproducao.json")
    if not items:
        return 0

    df = pd.DataFrame(items)
    df['data_hora_ini'] = pd.to_datetime(df.get('data_hora_ini'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df.get('data_hora_fim'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['situacao'] = 'F'
    df = df.dropna(subset=['data_hora_ini', 'data_hora_fim'])

    for col in ['quantidade', 'peso']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

    cols = ['op', 'recurso', 'produto', 'data_hora_ini', 'data_hora_fim',
            'quantidade', 'peso', 'situacao']

    df[[c for c in cols if c in df.columns]].to_sql(
        'pcpapproducao', engine, if_exists='append', index=False, chunksize=1000)
    return len(df)


def load_parada():
    """
    Campos no JSON: op, recurso, data_hora_ini, data_hora_fim, produto,
                    usuario_ini, etapa, etapa_1, versao, descricao_parada
    Campos na tabela: op, recurso, data_hora_ini, data_hora_fim, descricao
    Observações:
    - Arquivo em encoding latin-1
    - Campo é 'descricao_parada' (NÃO 'descricao' nem 'motivo_parada')
    - data_hora_ini/fim formato: "DD/MM/YYYY HH:MM"  (NÃO 'inicio'/'fim')
    """
    items = fix_and_load_json("pcpapparada.json")
    if not items:
        return 0

    df = pd.DataFrame(items)
    df['data_hora_ini'] = pd.to_datetime(df.get('data_hora_ini'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df.get('data_hora_fim'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['op'] = pd.to_numeric(df.get('op'), errors='coerce').fillna(0).astype(int)

    # Campo correto é 'descricao_parada', mapeado para 'descricao' na tabela
    df['descricao'] = df.get('descricao_parada', pd.Series(dtype=str)).fillna('NA')

    df = df.dropna(subset=['data_hora_ini', 'data_hora_fim'])

    cols = ['op', 'recurso', 'data_hora_ini', 'data_hora_fim', 'descricao']

    df[[c for c in cols if c in df.columns]].to_sql(
        'pcpapparada', engine, if_exists='append', index=False, chunksize=1000)
    return len(df)


def load_perda():
    """
    Campos no JSON: empresa, sequencial, op, recurso, quantidade, produto,
                    usuario, peso, etapa, versao, unidade, motivo_perda
    Campos na tabela: op, recurso, produto, data_hora, peso
    Observações:
    - NÃO HÁ campo 'data_hora' no JSON — será None (importado como NULL)
    - Vírgulas decimais já corrigidas pelo fix_and_load_json
    - motivo_perda existe mas não está na tabela destino atual
    """
    items = fix_and_load_json("pcpapperda.json")
    if not items:
        return 0

    df = pd.DataFrame(items)

    # data_hora não existe — cria coluna nula para manter compatibilidade com a tabela
    df['data_hora'] = pd.NaT

    for col in ['peso', 'quantidade']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

    cols = ['op', 'recurso', 'produto', 'data_hora', 'peso']

    df[[c for c in cols if c in df.columns]].to_sql(
        'pcpapperda', engine, if_exists='append', index=False, chunksize=1000)
    return len(df)


def load_op_recurso():
    """
    Campos no JSON: op, recurso, etapa, quantidade, data_prog_ini, data_prog_fim,
                    descricao_situacao, data_hora_fim, data_hora_ini, peso, produto, versao, op_principal
    Campos na tabela: op, recurso, etapa, quantidade, data_prog_ini, data_prog_fim,
                      descricao_situacao, data_hora_inicio, data_hora_fim,
                      c_quantidade_produzida, c_quantidade_perdida, peso, tempo_acerto,
                      produto, versao, op_principal
    """
    items = fix_and_load_json("pcpoprecurso.json")
    if not items:
        return 0

    df = pd.DataFrame(items)

    # Convertendo os timestamps (mapeando 'data_hora_ini' do JSON para 'data_hora_inicio' da tabela)
    df['data_prog_ini'] = pd.to_datetime(df.get('data_prog_ini'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_prog_fim'] = pd.to_datetime(df.get('data_prog_fim'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df.get('data_hora_fim'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_inicio'] = pd.to_datetime(df.get('data_hora_ini'), format='%d/%m/%Y %H:%M', errors='coerce')

    # Convertendo numéricos (incluindo o novo op_principal)
    cols_numericas = ['quantidade', 'c_quantidade_produzida', 'c_quantidade_perdida', 'peso', 'tempo_acerto', 'op_principal']
    for col in cols_numericas:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

    # Lista final com TODOS os campos do JSON + os extras do seu DW
    cols = ['op', 'recurso', 'etapa', 'quantidade', 'data_prog_ini', 'data_prog_fim',
            'descricao_situacao', 'data_hora_inicio', 'data_hora_fim',
            'c_quantidade_produzida', 'c_quantidade_perdida', 'peso', 'tempo_acerto',
            'produto', 'versao', 'op_principal']

    df[[c for c in cols if c in df.columns]].to_sql(
        'pcp_op_recurso', engine, if_exists='append', index=False, chunksize=1000)
    return len(df)


def load_ficha():
    items = fix_and_load_json("pcpficha.json")
    if not items:
        return 0
    df = pd.DataFrame(items)
    cols = ['produto', 'atributo', 'nome', 'valor_padrao', 'versao']
    df[[c for c in cols if c in df.columns]].to_sql(
        'pcp_ficha', engine, if_exists='append', index=False, chunksize=1000)
    return len(df)


def load_op():
    items = fix_and_load_json("pcpop.json")
    if not items:
        return 0
    df = pd.DataFrame(items)
    for col in ['data_inc', 'data_entrega']:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], format='%d/%m/%y', errors='coerce')
    for col in ['quantidade', 'peso', 'op_principal']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
    cols = ['op', 'produto', 'quantidade', 'situacao', 'data_inc', 'descricao_situacao',
            'data_entrega', 'composicao', 'versao', 'op_principal', 'peso', 'observacao']
    df[[c for c in cols if c in df.columns]].to_sql(
        'pcp_op', engine, if_exists='append', index=False, chunksize=1000)
    return len(df)


def load_cap_recurso():
    items = fix_and_load_json("pcpcaprecurso.json")
    if not items:
        return 0
    df = pd.DataFrame(items)
    for col in ['tempo_acerto', 'minutos_unidade', 'perc_eficiencia']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
    cols = ['codigo', 'unidade', 'nome', 'recurso', 'etapa', 'tempo_acerto',
            'minutos_unidade', 'recurso_padrao', 'perc_eficiencia']
    df[[c for c in cols if c in df.columns]].to_sql(
        'pcp_cap_recurso', engine, if_exists='append', index=False, chunksize=1000)
    return len(df)


# ==============================================================================
# DATABASE PREPARATION
# ==============================================================================
def prepare_database():
    print("🔨 Recriando estrutura do banco...")
    with engine.begin() as conn:
        tables = ["vw_dataset_ml", "pcpapproducao", "pcpapparada", "pcpapperda",
                  "pcpapinsumo", "pcp_op", "pcp_ficha", "pcp_cap_recurso", "pcp_op_recurso"]
        for t in tables:
            conn.execute(text(f"DROP {'VIEW' if t.startswith('vw_') else 'TABLE'} IF EXISTS {t} CASCADE"))

        conn.execute(text("CREATE TABLE pcpapproducao (op BIGINT, recurso INT, produto VARCHAR(50), data_hora_ini TIMESTAMP, data_hora_fim TIMESTAMP, quantidade NUMERIC(15,4), peso NUMERIC(15,4), situacao CHAR(1))"))
        conn.execute(text("CREATE TABLE pcpapparada (op BIGINT, recurso INT, data_hora_ini TIMESTAMP, data_hora_fim TIMESTAMP, descricao VARCHAR(100))"))
        conn.execute(text("CREATE TABLE pcpapperda (op BIGINT, recurso INT, produto VARCHAR(50), data_hora TIMESTAMP, peso NUMERIC(15,4))"))
        conn.execute(text("CREATE TABLE pcpapinsumo (sequencial BIGINT, op BIGINT, recurso INT, produto VARCHAR(50), insumo VARCHAR(50), quantidade NUMERIC(15,4), lote VARCHAR(50), data_hora TIMESTAMP, peso NUMERIC(15,4), situacao CHAR(1), etapa INT, tipo VARCHAR(100), insumo_1 VARCHAR(50), tipo_1 CHAR(1))"))
        conn.execute(text("CREATE TABLE pcp_op (op BIGINT, produto VARCHAR(50), quantidade NUMERIC(15,4), situacao CHAR(1), data_inc DATE, descricao_situacao VARCHAR(50), data_entrega DATE, composicao VARCHAR(50), versao VARCHAR(10), op_principal BIGINT, peso NUMERIC(15,4), observacao TEXT)"))
        conn.execute(text("CREATE TABLE pcp_ficha (produto VARCHAR(50), atributo INT, nome VARCHAR(100), valor_padrao TEXT, versao VARCHAR(10))"))
        conn.execute(text("CREATE TABLE pcp_cap_recurso (codigo VARCHAR(50), unidade VARCHAR(10), nome VARCHAR(100), recurso INT, etapa INT, tempo_acerto INT, minutos_unidade NUMERIC(15,8), recurso_padrao CHAR(1), perc_eficiencia NUMERIC(15,4))"))
        conn.execute(text("CREATE TABLE pcp_op_recurso (op BIGINT, recurso INT, etapa INT, quantidade NUMERIC(15,4), data_prog_ini TIMESTAMP, data_prog_fim TIMESTAMP, descricao_situacao VARCHAR(50), data_hora_inicio TIMESTAMP, data_hora_fim TIMESTAMP, c_quantidade_produzida NUMERIC(15,4), c_quantidade_perdida NUMERIC(15,4), peso NUMERIC(15,4), tempo_acerto INT, produto VARCHAR(50), versao VARCHAR(10), op_principal BIGINT)"))

def create_view():
    print("🧠 Criando VIEW ML...")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE VIEW vw_dataset_ml AS
            SELECT p.op, p.recurso AS id_maquina, p.produto,
                   EXTRACT(HOUR FROM p.data_hora_ini) AS hora_inicio,
                   EXTRACT(EPOCH FROM (p.data_hora_fim - p.data_hora_ini))/60 AS duracao_total_min,
                   COALESCE(perd.peso, 0) AS target_perda_kg
            FROM pcpapproducao p
            LEFT JOIN (SELECT op, SUM(peso) AS peso FROM pcpapperda GROUP BY op) perd
                ON p.op = perd.op
        """))


# ==============================================================================
# MAIN
# ==============================================================================
def run_etl():
    print("\n🚀 INICIANDO ETL MASTER...\n")
    prepare_database()

    counts = {
        "Produção":       load_producao(),
        "Parada":         load_parada(),
        "Perda":          load_perda(),
        "Insumo":         load_insumo(),
        "OP Recurso":     load_op_recurso(),
        "OP Geral":       load_op(),
        "Ficha Técnica":  load_ficha(),
        "Capacidade":     load_cap_recurso(),
    }

    create_view()

    print("\n🏁 RESUMO FINAL DA IMPORTAÇÃO:")
    for tabela, total in counts.items():
        status = "✅" if total > 0 else "⚠️ "
        print(f"  {status} {tabela}: {total} linhas.")
    print("\nPROCESSO CONCLUÍDO!\n")


if __name__ == "__main__":
    run_etl()