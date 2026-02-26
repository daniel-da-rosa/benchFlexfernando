import pandas as pd
import numpy as np
from sqlalchemy import create_engine
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

# Configuração
DB_URL = "postgresql://taskmaster:taskmaster@localhost:5432/benchflex_dw"
engine = create_engine(DB_URL)

def analyze_factory_health():
    """
    Realiza auditoria estatística e de ML na saúde da produção.
    Usa Isolation Forest + Z-Score para explicar anomalias perante o grupo.
    """
    try:
        # Carrega dados da View Holística
        df = pd.read_sql("SELECT * FROM vw_holistica_ml", engine)
    except Exception as e:
        return {"status": "error", "msg": f"Erro ao acessar DW: {str(e)}"}

    if df.empty or len(df) < 10: 
        return {"status": "warning", "msg": "Massa de dados insuficiente para detecção de anomalias."}

    # 1. Feature Engineering & Normalização
    # Criamos KPIs que independem do tamanho da OP para poder comparar fábricas/máquinas
    df['ratio_perda'] = df['peso_perda_kg'] / (df['peso_prod'] + 0.1)
    df['ratio_parada'] = df['tempo_parado_min'] / (df['duracao_minutos'] + 0.1)
    
    # Colunas para o algoritmo de IA
    features = [
        'duracao_minutos', 'velocidade_pc_min', 'qtd_paradas', 
        'tempo_parado_min', 'peso_perda_kg', 'ratio_perda', 'ratio_parada'
    ]
    
    model_df = df[features].fillna(0)
    
    # 2. IA Core - Detecção Multidimensional
    scaler = StandardScaler()
    X = scaler.fit_transform(model_df)
    
    # Contaminação em 5% (ajustável conforme o rigor da auditoria)
    iso = IsolationForest(contamination=0.05, random_state=42)
    df['anomaly_score'] = iso.fit_predict(X) 
    
    # 3. Estatística Inferencial (O "Gabarito")
    # Calculamos o Z-Score para explicar POR QUE a IA achou estranho
    for feat in ['ratio_perda', 'velocidade_pc_min']:
        mean = df[feat].mean()
        std = df[feat].std()
        df[f'z_{feat}'] = (df[feat] - mean) / (std + 0.0001)

    # 4. Construção da Resposta para a LLM
    anomalias = df[df['anomaly_score'] == -1].copy()
    
    response = {
        "status": "success",
        "metadata": {
            "total_analisado": len(df),
            "anomalias_detectadas": len(anomalias),
            "percentual_critico": round((len(anomalias)/len(df))*100, 2),
            "benchmark_grupo_perda_media": round(df['ratio_perda'].mean() * 100, 2)
        },
        "casos_criticos": []
    }

    # Detalhamento Explicativo (IA Interpretável)
    for _, row in anomalias.head(15).iterrows():
        diagnostico = []
        
        # Z-Score > 3 indica um outlier estatístico clássico (Regra de Ouro)
        if row['z_ratio_perda'] > 3:
            diagnostico.append(f"Perda Crítica: {round(row['z_ratio_perda'], 1)} desvios acima do padrão")
        
        if row['z_velocidade_pc_min'] > 2:
            diagnostico.append("Velocidade instável (Outlier de aceleração)")
            
        if row['ratio_perda'] > 0.05 and row['qtd_paradas'] == 0:
            diagnostico.append("Sangramento Silencioso: Perda alta sem interrupção de máquina")

        if not diagnostico:
            diagnostico.append("Inconsistência multidimensional detectada pelo Isolation Forest")

        response["casos_criticos"].append({
            "op": int(row['op']),
            "maquina": int(row['id_maquina']),
            "produto": str(row['id_produto']),
            "severidade": "ALTA" if row['z_ratio_perda'] > 3 else "MEDIA",
            "diagnostico_tecnico": diagnostico,
            "metricas": {
                "perda_percentual": f"{round(row['ratio_perda']*100, 2)}%",
                "velocidade": round(row['velocidade_pc_min'], 2)
            }
        })
    
    return response