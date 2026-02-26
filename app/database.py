import pandas as pd
from sqlalchemy import create_engine

# Substitua pelas suas credenciais reais (Ajustado para porta 5433 conforme seu script ETL original)
engine = create_engine('postgresql://taskmaster:taskmaster@localhost:5433/benchflex_dw')

def get_raw_table(table_name: str) -> pd.DataFrame:
    """Extrai 100% dos registros de uma tabela bruta do BenchFlex."""
    try:
        query = f'SELECT * FROM "{table_name}"'
        return pd.read_sql(query, engine)
    except Exception as e:
        print(f"⚠️ Erro ao extrair a tabela {table_name}: {e}")
        return pd.DataFrame() # Retorna DataFrame vazio se a tabela não existir para não quebrar o pipeline

def load_all_factory_data() -> dict:
    """
    Carrega as tabelas de chão de fábrica mapeadas.
    Retorna um dicionário de DataFrames para análise forense individual.
    """
    tabelas = [
        "pcp_agrtempos",   # Tempos de Produção
        "pcp_irog_geral",  # OEE Geral
        "pcp_irog_turno",  # OEE por Turno
        "pcpapparada",     # Paradas
        "pcpapperda",      # Perdas
        "pcpapproducao",   # Produção
        "pcpapinsumo"      # <--- ADICIONADO: Insumos (Obrigatório para o Balanço de Massa!)
    ]
    return {tab: get_raw_table(tab) for tab in tabelas}

def get_training_data() -> pd.DataFrame:
    """
    Extrai e consolida os dados de produção, perdas e insumos 
    para treinar o modelo de Machine Learning do BenchFlex.
    """
    query = """
        SELECT 
            p.op,
            p.recurso AS id_maquina,
            p.produto AS id_produto,
            EXTRACT(HOUR FROM p.data_hora_ini) AS hora_inicio,
            p.peso AS peso_produzido,
            COALESCE(perd.peso_perda, 0) AS target_perda_kg,
            COALESCE(ins.peso_insumo_total, 0) AS peso_insumo_total,
            COALESCE(ins.qtd_lotes, 0) AS qtd_lotes_insumo
        FROM pcpapproducao p
        LEFT JOIN (
            SELECT op, recurso, SUM(peso) AS peso_perda 
            FROM pcpapperda 
            GROUP BY op, recurso
        ) perd ON p.op = perd.op AND p.recurso = perd.recurso
        LEFT JOIN (
            SELECT op, recurso, SUM(peso) AS peso_insumo_total, COUNT(DISTINCT lote) AS qtd_lotes
            FROM pcpapinsumo 
            GROUP BY op, recurso
        ) ins ON p.op = ins.op AND p.recurso = ins.recurso
        WHERE p.op IS NOT NULL
    """
    try:
        return pd.read_sql(query, engine)
    except Exception as e:
        print(f"⚠️ Erro ao gerar dados de treinamento: {e}")
        return pd.DataFrame()