import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest
from core.types import SkillResult, sanitize_payload

class SkillDetectarAnomalias:
    def __init__(self, data_manager):
        self.dm = data_manager # Injeção do gerenciador de dados

    def execute(self, maquina_id: str, periodo_dias: int = 7) -> SkillResult:
        try:
            # 1. Carrega dados (Do Redis ou Parquet)
            df = self.dm.get_machine_data(maquina_id, dias=periodo_dias)
            
            if df.empty or len(df) < 20:
                return SkillResult("detectar_anomalias", False, {}, "Dados insuficientes (<20 amostras)")

            # 2. Prepara Features (apenas numéricas)
            features = ['temperatura', 'vibracao', 'pressao', 'velocidade', 'target_perda']
            df_clean = df[features].dropna()

            # 3. Isolation Forest (Detecta Outliers Multidimensionais)
            # Contamination 0.05 = assumimos que 5% dos dados são ruído/problema
            iso = IsolationForest(contamination=0.05, random_state=42)
            df_clean['is_anomaly'] = iso.fit_predict(df_clean[features])
            
            anomalias = df_clean[df_clean['is_anomaly'] == -1]
            normais = df_clean[df_clean['is_anomaly'] == 1]

            # 4. Análise de Causa Raiz (A Mágica)
            # Para cada anomalia, descobrimos qual coluna desviou mais da média normal
            insights = []
            
            # Médias do comportamento normal
            medias_normais = normais[features].mean()
            desvios_padrao = normais[features].std()

            for idx, row in anomalias.iterrows():
                motivos = []
                for col in features:
                    # Z-Score: Quantos desvios padrão longe da média?
                    if desvios_padrao[col] == 0: continue
                    z_score = (row[col] - medias_normais[col]) / desvios_padrao[col]
                    
                    if abs(z_score) > 2.0: # Se desviou mais que 2 sigmas
                        motivos.append({
                            "feature": col,
                            "valor_anomalo": row[col],
                            "valor_normal_esperado": medias_normais[col],
                            "gravidade_zscore": abs(z_score)
                        })
                
                # Ordena os motivos pelo mais grave
                motivos = sorted(motivos, key=lambda x: x['gravidade_zscore'], reverse=True)

                insights.append({
                    "timestamp": str(idx), # Assumindo índice datetime
                    "top_causas": motivos[:3] # Top 3 culpados
                })

            return SkillResult(
                skill_name="detectar_anomalias",
                success=True,
                data=sanitize_payload({
                    "total_analisado": len(df_clean),
                    "total_anomalias": len(anomalias),
                    "taxa_anomalia": len(anomalias)/len(df_clean),
                    "detalhamento_anomalias": insights
                })
            )

        except Exception as e:
            return SkillResult("detectar_anomalias", False, {}, str(e))