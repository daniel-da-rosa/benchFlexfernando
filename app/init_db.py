# app/init_db.py
from sqlalchemy import create_engine, text

# Conexão com o Docker
DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5432/benchflex_dw"
engine = create_engine(DATABASE_URL)

def init_db():
    print("🔨 Populando Banco com Dados Fakes...")
    with engine.connect() as conn:
        conn.commit() # Garante transação limpa
        
        # 1. Limpa TUDO
        conn.execute(text("DROP VIEW IF EXISTS vw_dataset_ml CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapproducao CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapparada CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapperda CASCADE"))
        
        # 2. Cria Tabelas
        conn.execute(text("CREATE TABLE pcpapproducao (op BIGINT, recurso INT, produto VARCHAR(50), data_hora_ini TIMESTAMP, data_hora_fim TIMESTAMP, quantidade NUMERIC, peso NUMERIC, situacao CHAR(1))"))
        conn.execute(text("CREATE TABLE pcpapparada (op BIGINT, recurso INT, data_hora_ini TIMESTAMP, data_hora_fim TIMESTAMP, motivo INT)"))
        conn.execute(text("CREATE TABLE pcpapperda (op BIGINT, recurso INT, produto VARCHAR(50), peso NUMERIC, motivo INT)"))
        
        # 3. Insere Dados (O Ingrediente)
        # OP 1: Boa (Sem perda)
        conn.execute(text("INSERT INTO pcpapproducao VALUES (1, 50, '101', '2024-01-01 08:00:00', '2024-01-01 10:00:00', 1000, 1000, 'F')"))
        # OP 2: Ruim (Com Parada e Perda)
        conn.execute(text("INSERT INTO pcpapproducao VALUES (2, 50, '101', '2024-01-01 13:00:00', '2024-01-01 16:00:00', 1000, 900, 'F')"))
        conn.execute(text("INSERT INTO pcpapparada VALUES (2, 50, '2024-01-01 14:00:00', '2024-01-01 14:30:00', 1)"))
        conn.execute(text("INSERT INTO pcpapperda VALUES (2, 50, '101', 100, 1)"))
        
        # 4. Cria a View
        conn.execute(text("""
            CREATE VIEW vw_dataset_ml AS
            SELECT 
                p.op, p.recurso as id_maquina, 
                CAST(p.produto AS INTEGER) as id_produto,
                EXTRACT(HOUR FROM p.data_hora_ini) as hora_inicio,
                EXTRACT(EPOCH FROM (p.data_hora_fim - p.data_hora_ini))/60 as duracao_total_min,
                COALESCE(par.tempo, 0) as tempo_parado_min,
                COALESCE(par.qtd, 0) as qtd_interrupcoes,
                COALESCE(perd.peso, 0) as target_perda_kg
            FROM pcpapproducao p
            LEFT JOIN (SELECT op, SUM(EXTRACT(EPOCH FROM (data_hora_fim - data_hora_ini))/60) as tempo, COUNT(*) as qtd FROM pcpapparada GROUP BY op) par ON p.op = par.op
            LEFT JOIN (SELECT op, SUM(peso) as peso FROM pcpapperda GROUP BY op) perd ON p.op = perd.op
        """))
        conn.commit()
        print("✅ Dados Inseridos!")

if __name__ == "__main__":
    init_db()