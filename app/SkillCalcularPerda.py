# skills/skill_calcular_perda.py
from dataclasses import dataclass
from typing import Dict, Any
import pandas as pd
import numpy as np

@dataclass
class SkillResult:
    """Resultado padronizado de qualquer skill"""
    skill_name: str
    data: Dict[str, Any]
    success: bool
    error: str = ""

class SkillCalcularPerda:
    """
    Skill: Calcular previsão de perda usando XGBoost
    Input: dados da OP (produto, máquina, hora, etc)
    Output: previsão + confiança
    """
    
    def __init__(self, brain):
        self.brain = brain
    
    def execute(self, input_data: dict) -> SkillResult:
        try:
            # Usa o pipeline existente
            pred_result = self.brain.predict(input_data)
            
            return SkillResult(
                skill_name="calcular_perda",
                success=True,
                data={
                    "previsao_kg": pred_result['previsao_kg'],
                    "comparativo": pred_result['comparativo']
                }
            )
        except Exception as e:
            return SkillResult(
                skill_name="calcular_perda",
                success=False,
                error=str(e),
                data={}
            )

# skills/skill_benchmark_maquinas.py
class SkillBenchmarkMaquinas:
    """
    Skill: Comparar máquinas por eficiência
    Input: id_produto
    Output: ranking de máquinas (melhor → pior)
    """
    
    def __init__(self, brain):
        self.brain = brain
    
    def execute(self, id_produto: str) -> SkillResult:
        if not self.brain.stats:
            return SkillResult(
                skill_name="benchmark_maquinas",
                success=False,
                error="Estatísticas não disponíveis",
                data={}
            )
        
        df_maq = self.brain.stats['machines']
        maqs_prod = df_maq[
            df_maq['id_produto'].isin([id_produto, str(id_produto)])
        ].sort_values('mean')
        
        if maqs_prod.empty:
            return SkillResult(
                skill_name="benchmark_maquinas",
                success=False,
                error=f"Sem dados para produto {id_produto}",
                data={}
            )
        
        ranking = []
        for idx, row in maqs_prod.iterrows():
            ranking.append({
                "maquina": str(row['id_maquina']),
                "perda_media_kg": round(row['mean'], 2),
                "num_ops": int(row['count']),
                "rank": len(ranking) + 1
            })
        
        return SkillResult(
            skill_name="benchmark_maquinas",
            success=True,
            data={
                "produto": id_produto,
                "ranking": ranking,
                "melhor_maquina": ranking[0] if ranking else None,
                "pior_maquina": ranking[-1] if ranking else None
            }
        )

# skills/skill_detectar_anomalias.py
from sklearn.ensemble import IsolationForest

class SkillDetectarAnomalias:
    """
    Skill: Detectar padrões anômalos em perdas
    Input: histórico de perdas (última semana/mês)
    Output: pontos anômalos + score
    """
    
    def __init__(self, brain):
        self.brain = brain
    
    def execute(self, maquina_id: str, periodo_dias: int = 7) -> SkillResult:
        from .database import get_training_data
        
        df = get_training_data()
        
        # Filtra pela máquina e período
        df_maq = df[df['id_maquina'] == str(maquina_id)].tail(periodo_dias * 3)
        
        if len(df_maq) < 10:
            return SkillResult(
                skill_name="detectar_anomalias",
                success=False,
                error="Dados insuficientes",
                data={}
            )
        
        # Isolation Forest
        iso_forest = IsolationForest(contamination=0.1, random_state=42)
        df_maq['anomaly_score'] = iso_forest.fit_predict(
            df_maq[['target_perda_kg']].values
        )
        
        anomalias = df_maq[df_maq['anomaly_score'] == -1]
        
        return SkillResult(
            skill_name="detectar_anomalias",
            success=True,
            data={
                "maquina": maquina_id,
                "periodo_dias": periodo_dias,
                "total_ops": len(df_maq),
                "anomalias_detectadas": len(anomalias),
                "ops_anomalas": anomalias[['op', 'target_perda_kg', 'id_produto']].to_dict('records'),
                "percentual_anomalias": round(len(anomalias) / len(df_maq) * 100, 1)
            }
        )

# skills/skill_correlacao_fatores.py
from scipy.stats import pearsonr

class SkillCorrelacaoFatores:
    """
    Skill: Identificar quais fatores correlacionam com perda
    Input: filtros (produto, máquina, período)
    Output: ranking de correlações
    """
    
    def execute(self, filtros: dict = None) -> SkillResult:
        from .database import get_training_data
        
        df = get_training_data()
        
        # Aplica filtros se fornecidos
        if filtros:
            if 'id_produto' in filtros:
                df = df[df['id_produto'] == str(filtros['id_produto'])]
            if 'id_maquina' in filtros:
                df = df[df['id_maquina'] == str(filtros['id_maquina'])]
        
        if len(df) < 30:
            return SkillResult(
                skill_name="correlacao_fatores",
                success=False,
                error="Dados insuficientes para correlação",
                data={}
            )
        
        # Calcula correlação de todas features numéricas com target
        numeric_cols = df.select_dtypes(include=['int64', 'float64']).columns
        correlacoes = []
        
        for col in numeric_cols:
            if col == 'target_perda_kg':
                continue
            
            # Remove NaN
            valid_data = df[[col, 'target_perda_kg']].dropna()
            
            if len(valid_data) < 30:
                continue
            
            corr, p_value = pearsonr(valid_data[col], valid_data['target_perda_kg'])
            
            if abs(corr) > 0.1:  # Só correlações relevantes
                correlacoes.append({
                    "fator": col,
                    "correlacao": round(corr, 3),
                    "p_value": round(p_value, 4),
                    "significante": p_value < 0.05,
                    "direcao": "aumenta_perda" if corr > 0 else "reduz_perda"
                })
        
        # Ordena por correlação absoluta
        correlacoes = sorted(correlacoes, key=lambda x: abs(x['correlacao']), reverse=True)
        
        return SkillResult(
            skill_name="correlacao_fatores",
            success=True,
            data={
                "filtros_aplicados": filtros or {},
                "num_amostras": len(df),
                "correlacoes": correlacoes[:10],  # Top 10
                "fator_mais_impactante": correlacoes[0] if correlacoes else None
            }
        )

# skills/skill_comparar_gold.py
class SkillCompararGold:
    """
    Skill: Comparar performance local com benchmark GOLD
    Input: metrica, valor_local, cluster_id
    Output: percentil, gap, empresas similares
    """
    
    def __init__(self, gold_stats):
        """
        gold_stats = {
            'cluster_X': {
                'perda_media_kg': [distribuição de valores],
                'p50': X, 'p75': Y, 'p90': Z
            }
        }
        """
        self.gold = gold_stats
    
    def execute(self, metrica: str, valor_local: float, cluster_id: str = "default") -> SkillResult:
        
        if cluster_id not in self.gold:
            return SkillResult(
                skill_name="comparar_gold",
                success=False,
                error=f"Cluster {cluster_id} não encontrado",
                data={}
            )
        
        bench = self.gold[cluster_id]
        
        # Calcula percentil
        distribuicao = bench.get(metrica, [])
        if not distribuicao:
            return SkillResult(
                skill_name="comparar_gold",
                success=False,
                error=f"Métrica {metrica} não disponível",
                data={}
            )
        
        percentil = np.percentile(distribuicao, 
                                  sum(1 for x in distribuicao if x <= valor_local) / len(distribuicao) * 100)
        
        p50 = bench.get('p50', 0)
        gap_absoluto = valor_local - p50
        gap_percentual = (gap_absoluto / p50 * 100) if p50 > 0 else 0
        
        # Classifica performance
        if percentil <= 25:
            classificacao = "excelente"
        elif percentil <= 50:
            classificacao = "acima_da_media"
        elif percentil <= 75:
            classificacao = "na_media"
        else:
            classificacao = "abaixo_da_media"
        
        return SkillResult(
            skill_name="comparar_gold",
            success=True,
            data={
                "metrica": metrica,
                "valor_local": valor_local,
                "cluster": cluster_id,
                "percentil": round(percentil, 1),
                "benchmark_p50": p50,
                "benchmark_p75": bench.get('p75', 0),
                "benchmark_p90": bench.get('p90', 0),
                "gap_absoluto": round(gap_absoluto, 2),
                "gap_percentual": round(gap_percentual, 1),
                "classificacao": classificacao,
                "melhor_que_percentual_empresas": round(100 - percentil, 1)
            }
        )