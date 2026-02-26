import json
import re
import pandas as pd
from sqlalchemy import create_engine, text
import os

# ==============================================================================
# CONFIG & PATHS
# ==============================================================================
DATABASE_URL = DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5433/benchflex_dw"
engine = create_engine(DATABASE_URL)
JSON_DIR = os.path.dirname(os.path.abspath(__file__))

# ==============================================================================
# ENGINE DE PARSE (ROBUSTO E PROFISSIONAL)
# ==============================================================================
def fix_and_load_json(filename):
    filepath = os.path.join(JSON_DIR, filename)

    if not os.path.exists(filepath):
        print(f"⚠️ Arquivo {filename} não encontrado.")
        return []

    print(f"🔧 Carregando {filename}...")

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
    except UnicodeDecodeError:
        with open(filepath, 'r', encoding='latin-1') as f:
            content = f.read()

    # Corrige vírgula inicial se existir
    content = content.strip()
    if content.startswith(','):
        content = content[1:]

    # Se existir "items": extrai apenas o array
    if '"items"' in content:
        start = content.find('[')
        end = content.rfind(']')
        if start != -1 and end != -1:
            content = content[start:end+1]

    # Corrige decimais com vírgula
    content = re.sub(r'(\d),(\d)', r'\1.\2', content)

    try:
        return json.loads(content)
    except Exception as e:
        print(f"❌ Erro ao carregar JSON ({filename}): {e}")
        return []

# ==============================================================================
# LOADERS
# ==============================================================================

def load_ficha():
    items = fix_and_load_json("pcpficha.json")
    if not items: return 0
    
    df = pd.DataFrame(items)
    
    cols = ['produto', 'atributo', 'nome', 'valor_padrao', 'versao']
    df_final = df[[c for c in cols if c in df.columns]].copy()
    
    df_final.to_sql('pcp_ficha', engine, if_exists='append', index=False)
    return len(df_final)

def load_producao():
    items = fix_and_load_json("producao.json")
    if not items: return 0
    df = pd.DataFrame(items)
    
    df['produto'] = df.get('produto', '').astype(str).str.split('\\').str[0]
    df['data_hora_ini'] = pd.to_datetime(df.get('inicio'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df.get('fim'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['situacao'] = 'F'
    df = df.dropna(subset=['data_hora_ini', 'data_hora_fim'])
    
    cols = ['op','recurso','produto','data_hora_ini','data_hora_fim','quantidade','peso','situacao']
    df[[c for c in cols if c in df.columns]].to_sql('pcpapproducao', engine, if_exists='append', index=False)
    return len(df)

def load_parada():
    items = fix_and_load_json("parada.json")
    if not items: return 0
    df = pd.DataFrame(items)
    
    df['data_hora_ini'] = pd.to_datetime(df.get('inicio', df.get('incio')), format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df.get('fim'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['op'] = pd.to_numeric(df.get('op'), errors='coerce').fillna(0).astype(int)
    df['descricao'] = df.get('descricao', df.get('motivo_parada', 'NA')).fillna('NA')
    
    df = df.dropna(subset=['data_hora_ini','data_hora_fim'])
    
    cols = ['op','recurso','data_hora_ini','data_hora_fim','descricao']
    df[[c for c in cols if c in df.columns]].to_sql('pcpapparada', engine, if_exists='append', index=False)
    return len(df)

def load_perda():
    items = fix_and_load_json("perda.json")
    if not items: return 0
    df = pd.DataFrame(items)
    
    df['data_hora'] = pd.to_datetime(df.get('data_hora'), format='%d/%m/%Y %H:%M', errors='coerce')
    
    cols = ['op','recurso','produto','data_hora','peso']
    df[[c for c in cols if c in df.columns]].to_sql('pcpapperda', engine, if_exists='append', index=False)
    return len(df)

def load_op_recurso():
    items = fix_and_load_json("pcpoprecurso.json")
    if not items: return 0
    df = pd.DataFrame(items)
    
    df['data_prog_ini'] = pd.to_datetime(df.get('data_prog_ini'), format='%d/%m/%y', errors='coerce')
    df['data_prog_fim'] = pd.to_datetime(df.get('data_prog_fim'), format='%d/%m/%y', errors='coerce')
    df['data_hora_inicio'] = pd.to_datetime(df.get('data_hora_inicio'), format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df.get('data_hora_fim'), format='%d/%m/%Y %H:%M', errors='coerce')
    
    for col in ['quantidade', 'c_quantidade_produzida', 'c_quantidade_perdida', 'peso', 'tempo_acerto']:
        if col in df.columns: 
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
            
    cols = ['op', 'recurso', 'etapa', 'quantidade', 'data_prog_ini', 'data_prog_fim',
            'descricao_situacao', 'data_hora_inicio', 'data_hora_fim',
            'c_quantidade_produzida', 'c_quantidade_perdida', 'peso', 'tempo_acerto']
            
    df[[c for c in cols if c in df.columns]].to_sql('pcp_op_recurso', engine, if_exists='append', index=False)
    return len(df)

def load_op():
    items = fix_and_load_json("pcpop.json")
    if not items: return 0
    df = pd.DataFrame(items)
    
    for col in ['data_inc', 'data_entrega']:
        if col in df.columns: 
            df[col] = pd.to_datetime(df[col], format='%d/%m/%y', errors='coerce')
            
    for col in ['quantidade', 'peso', 'op_principal']:
        if col in df.columns: 
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
            
    cols = ['op','produto','quantidade','situacao','data_inc','descricao_situacao',
            'data_entrega','composicao','versao','op_principal','peso','observacao']
            
    df[[c for c in cols if c in df.columns]].to_sql('pcp_op', engine, if_exists='append', index=False)
    return len(df)

def load_cap_recurso():
    items = fix_and_load_json("pcpcaprecurso.json")
    if not items: return 0
    df = pd.DataFrame(items)
    
    for col in ['tempo_acerto', 'minutos_unidade', 'perc_eficiencia']:
        if col in df.columns: 
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
            
    cols = ['codigo','unidade','nome','recurso','etapa','tempo_acerto',
            'minutos_unidade','recurso_padrao','perc_eficiencia']
            
    df[[c for c in cols if c in df.columns]].to_sql('pcp_cap_recurso', engine, if_exists='append', index=False)
    return len(df)

# ==============================================================================
# DATABASE PREPARATION
# ==============================================================================
def prepare_database():
    print("🔨 Recriando estrutura do banco...")
    with engine.begin() as conn:
        tables = ["vw_dataset_ml", "pcpapproducao", "pcpapparada", "pcpapperda", 
                  "pcp_op", "pcp_ficha", "pcp_cap_recurso", "pcp_op_recurso"]
        for t in tables:
            conn.execute(text(f"DROP {'VIEW' if t.startswith('vw_') else 'TABLE'} IF EXISTS {t} CASCADE"))

        conn.execute(text("CREATE TABLE pcpapproducao (op BIGINT, recurso INT, produto VARCHAR(50), data_hora_ini TIMESTAMP, data_hora_fim TIMESTAMP, quantidade NUMERIC(15,4), peso NUMERIC(15,4), situacao CHAR(1))"))
        conn.execute(text("CREATE TABLE pcpapparada (op BIGINT, recurso INT, data_hora_ini TIMESTAMP, data_hora_fim TIMESTAMP, descricao VARCHAR(100))"))
        conn.execute(text("CREATE TABLE pcpapperda (op BIGINT, recurso INT, produto VARCHAR(50), data_hora TIMESTAMP, peso NUMERIC(15,4))"))
        conn.execute(text("CREATE TABLE pcp_op (op BIGINT, produto VARCHAR(50), quantidade NUMERIC(15,4), situacao CHAR(1), data_inc DATE, descricao_situacao VARCHAR(50), data_entrega DATE, composicao VARCHAR(50), versao VARCHAR(10), op_principal BIGINT, peso NUMERIC(15,4), observacao TEXT)"))
        conn.execute(text("CREATE TABLE pcp_ficha (produto VARCHAR(50), atributo INT, nome VARCHAR(100), valor_padrao TEXT, versao VARCHAR(10))"))
        conn.execute(text("CREATE TABLE pcp_cap_recurso (codigo VARCHAR(50), unidade VARCHAR(10), nome VARCHAR(100), recurso INT, etapa INT, tempo_acerto INT, minutos_unidade NUMERIC(15,8), recurso_padrao CHAR(1), perc_eficiencia NUMERIC(15,4))"))
        conn.execute(text("CREATE TABLE pcp_op_recurso (op BIGINT, recurso INT, etapa INT, quantidade NUMERIC(15,4), data_prog_ini DATE, data_prog_fim DATE, descricao_situacao VARCHAR(50), data_hora_inicio TIMESTAMP, data_hora_fim TIMESTAMP, c_quantidade_produzida NUMERIC(15,4), c_quantidade_perdida NUMERIC(15,4), peso NUMERIC(15,4), tempo_acerto INT)"))

def create_view():
    print("🧠 Criando VIEW ML...")
    with engine.begin() as conn:
        conn.execute(text("CREATE VIEW vw_dataset_ml AS SELECT p.op, p.recurso AS id_maquina, p.produto, EXTRACT(HOUR FROM p.data_hora_ini) AS hora_inicio, EXTRACT(EPOCH FROM (p.data_hora_fim - p.data_hora_ini))/60 AS duracao_total_min, COALESCE(perd.peso,0) AS target_perda_kg FROM pcpapproducao p LEFT JOIN (SELECT op, SUM(peso) AS peso FROM pcpapperda GROUP BY op) perd ON p.op = perd.op"))

# ==============================================================================
# MAIN
# ==============================================================================
def run_etl():
    print("\n🚀 INICIANDO ETL MASTER (VERSÃO INDUSTRIAL)...\n")
    prepare_database()
    
    counts = {
        "Produção": load_producao(),
        "Parada": load_parada(),
        "Perda": load_perda(),
        "OP Recurso": load_op_recurso(),
        "OP Geral": load_op(),
        "Ficha Técnica": load_ficha(),
        "Capacidade": load_cap_recurso()
    }

    create_view()
    
    print("\n🏁 RESUMO FINAL DA IMPORTAÇÃO:")
    for tabela, total in counts.items():
        print(f"✅ {tabela}: {total} linhas.")
    print("\nPROCESSO CONCLUÍDO COM SUCESSO!\n")

if __name__ == "__main__":
    run_etl()