import pandas as pd
from sqlalchemy import create_engine, text
import os

# ==============================================================================
# CONFIGURAÇÃO DE CONEXÃO
# ==============================================================================
DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5432/benchflex_dw"
engine = create_engine(DATABASE_URL)

def create_indexes():
    """Cria índices para acelerar os joins da VIEW de ML e consultas frequentes"""
    print("⚡ Criando índices de performance...")
    with engine.begin() as conn:
        # Índices nas colunas de junção (OP)
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_prod_op ON pcpapproducao(op);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_par_op ON pcpapparada(op);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_per_op ON pcpapperda(op);"))
        
        # Índices em chaves estrangeiras e recursos
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_prod_recurso ON pcpapproducao(recurso);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_op_recurso_op ON pcp_op_recurso(op);"))
    print("✅ Índices criados com sucesso.")

def create_ml_view():
    """Cria a View consolidada para treinamento de modelos de Machine Learning"""
    print("🧠 Atualizando VIEW vw_dataset_ml...")
    with engine.begin() as conn:
        conn.execute(text("DROP VIEW IF EXISTS vw_dataset_ml CASCADE;"))
        conn.execute(text("""
            CREATE VIEW vw_dataset_ml AS
            SELECT 
                p.op,
                p.recurso AS id_maquina,
                -- Limpa o código do produto para garantir que seja numérico para o modelo
                CAST(NULLIF(regexp_replace(p.produto, '[^0-9]', '', 'g'), '') AS INTEGER) AS id_produto,
                p.quantidade AS qtd_produzida,
                p.peso AS peso_produzido,
                EXTRACT(HOUR FROM p.data_hora_ini) AS hora_inicio,
                -- Cálculo de duração total em minutos
                EXTRACT(EPOCH FROM (p.data_hora_fim - p.data_hora_ini))/60 AS duracao_total_min,
                -- Agregação de paradas
                COALESCE(par.tempo_parado_min, 0) AS tempo_parado_min,
                COALESCE(par.qtd_paradas, 0) AS qtd_interrupcoes,
                -- Target: Peso total de perda
                COALESCE(perd.peso_perda, 0) AS target_perda_kg
            FROM pcpapproducao p
            LEFT JOIN (
                SELECT 
                    op, 
                    SUM(EXTRACT(EPOCH FROM (data_hora_fim - data_hora_ini))/60) AS tempo_parado_min,
                    COUNT(*) AS qtd_paradas
                FROM pcpapparada 
                WHERE op > 0 
                GROUP BY op
            ) par ON p.op = par.op
            LEFT JOIN (
                SELECT 
                    op, 
                    SUM(peso) AS peso_perda 
                FROM pcpapperda 
                WHERE op > 0 
                GROUP BY op
            ) perd ON p.op = perd.op
            WHERE p.data_hora_ini IS NOT NULL 
              AND p.data_hora_fim IS NOT NULL;
        """))
    print("✅ View de ML criada com sucesso.")

def optimize_database():
    """Executa a rotina completa de otimização"""
    print("\n🚀 INICIANDO OTIMIZAÇÃO DO BANCO DE DADOS...\n")
    try:
        create_indexes()
        create_ml_view()
        print("\n✨ BANCO DE DADOS OTIMIZADO PARA ML!\n")
    except Exception as e:
        print(f"❌ Erro durante a otimização: {e}")

if __name__ == "__main__":
    optimize_database()