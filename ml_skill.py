import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import LabelEncoder
import traceback

# Configuração de Ambiente com Fallback
DEFAULT_HOST = '168.75.64.91'
DEFAULT_PORT = '9000'

def build_engine(user, password, database, host=None, port=None):
    """Função auxiliar interna para conexão."""
    h = host if host and str(host).strip() else DEFAULT_HOST
    p = port if port and str(port).strip() else DEFAULT_PORT
    url = f"postgresql+psycopg2://{user}:{password}@{h}:{p}/{database}"
    return create_engine(url)

# --- SKILL 1: MOTOR DE AUDITORIA (ML CORE) ---
def skill_executar_auditoria_tenet(user, password, database, tabela, alvo, host=None, port=None):
    """
    Varre a tabela em busca de anomalias comportamentais e salva na tabela de insights.
    """
    try:
        engine = build_engine(user, password, database, host, port)
        
        # 1. Carga com Casting para evitar erro de timestamp 'ano 217'
        with engine.connect() as conn:
            cols_res = conn.execute(text(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name = '{tabela}'"))
            selecao, cols_data = [], []
            for row in cols_res:
                c_name, c_type = row[0], row[1].upper()
                if 'DATE' in c_type or 'TIME' in c_type or any(x in c_name.lower() for x in ['data', 'emissao']):
                    selecao.append(f"CAST({c_name} AS TEXT) AS {c_name}")
                    cols_data.append(c_name)
                else:
                    selecao.append(c_name)
            
            df = pd.read_sql(text(f"SELECT {', '.join(selecao)} FROM {tabela} LIMIT 15000"), conn)

        if df.empty:
            return {"status": "erro", "detalhe": "Tabela sem dados."}

        # 2. Vetorização (Normalização para o modelo de IA)
        df_ml = df.copy()
        for col in df_ml.columns:
            if col in cols_data:
                dt_series = pd.to_datetime(df[col], errors='coerce').fillna(pd.Timestamp(0))
                df_ml[col] = dt_series.astype('int64') // 10**9
            elif df_ml[col].dtype == 'object':
                df_ml[col] = LabelEncoder().fit_transform(df_ml[col].fillna('N/A').astype(str))
            else:
                df_ml[col] = pd.to_numeric(df_ml[col], errors='coerce').fillna(0)

        # 3. Treinamento Isolation Forest
        model = IsolationForest(contamination=0.05, random_state=42)
        model.fit(df_ml)
        
        anomalias_idx = np.where(model.predict(df_ml) == -1)[0]
        
        # 4. Extração de Drivers (Nexo Causal)
        top_features = []
        if len(anomalias_idx) > 0:
            variancia = np.var(df_ml.iloc[anomalias_idx], axis=0)
            top_features = df_ml.columns[np.argsort(variancia)[-3:].values].tolist()
        
        # 5. Persistência
        df_anomalias = df.iloc[anomalias_idx].copy()
        df_anomalias['motivo_tecnico'] = f"Drivers: {', '.join(top_features)}"
        df_anomalias.to_sql('tenet_insights_comportamentais', engine, if_exists='append', index=False)

        return {
            "status": "sucesso",
            "analisados": len(df),
            "insights": len(df_anomalias),
            "nexo_causal_global": f"Variáveis críticas: {', '.join(top_features)}",
            "instrucao_llm": f"Análise concluída. Informe os {len(df_anomalias)} insights baseados em {', '.join(top_features)}."
        }
    except Exception as e:
        return {"status": "erro", "detalhe": str(e)}

# --- SKILL 2: EXPLORADOR DE INSIGHTS (QUERY DINÂMICA) ---
def skill_explorar_insights_tenet(user, password, database, query_customizada: str = None, host=None, port=None):
    """
    Permite à LLM consultar a tabela de insights para responder perguntas de negócio.
    """
    try:
        engine = build_engine(user, password, database, host, port)
        sql = query_customizada if query_customizada else "SELECT * FROM tenet_insights_comportamentais LIMIT 10"

        with engine.connect() as conn:
            df_res = pd.read_sql(text(sql), conn)

        return {
            "status": "sucesso",
            "dados": df_res.to_dict(orient='records'),
            "instrucao_llm": "Traduza os dados para uma linguagem executiva, focando nos desvios encontrados."
        }
    except Exception as e:
        return {"status": "erro", "detalhe": str(e)}