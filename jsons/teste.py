def debug_view_counts():
    with engine.connect() as conn:
        # 1. Checa as tabelas físicas
        prod = conn.execute(text("SELECT count(*) FROM pcpapproducao")).scalar()
        parada = conn.execute(text("SELECT count(*) FROM pcpapparada")).scalar()
        
        # 2. Checa a View (Onde o problema deve estar)
        view = conn.execute(text("SELECT count(*) FROM vw_dataset_ml")).scalar()
        
        print(f"--- DEBUG REPORT ---")
        print(f"Tabela Producao: {prod} registros")
        print(f"Tabela Parada:   {parada} registros")
        print(f"View ML:         {view} registros")
        
        if view < 20:
            # Pega uma amostra para ver por que o WHERE está filtrando
            sample = conn.execute(text("SELECT produto FROM pcpapproducao LIMIT 5")).fetchall()
            print(f"Amostra de 'produto': {sample}")

debug_view_counts()