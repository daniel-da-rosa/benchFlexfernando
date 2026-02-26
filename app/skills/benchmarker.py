from scipy import stats
from core.types import SkillResult, sanitize_payload

class SkillComparativoMercado:
    def __init__(self, data_manager):
        self.dm = data_manager

    def execute(self, metrica: str, valor_cliente: float, categoria_maquina: str) -> SkillResult:
        """
        Compara o valor do cliente contra a distribuição global (Benchmark)
        """
        try:
            # df_bench tem colunas: [valor, empresa_id, data] filtrado pela categoria
            df_bench = self.dm.get_benchmark_data(categoria_maquina, metrica)
            
            valores_mercado = df_bench['valor'].values
            
            if len(valores_mercado) < 50:
                return SkillResult("comparativo_mercado", False, {}, "Amostra de benchmark insuficiente")

            # 1. Percentil (0 a 100)
            # Ex: 90 significa que você é maior que 90% do mercado (ruim se for perda)
            percentil = stats.percentileofscore(valores_mercado, valor_cliente)
            
            # 2. Z-Score (Desvios Padrão)
            # Z = 0 (na média), Z = +2 (muito acima), Z = -2 (muito abaixo)
            media_mercado = valores_mercado.mean()
            std_mercado = valores_mercado.std()
            z_score = (valor_cliente - media_mercado) / std_mercado
            
            # 3. Classificação Semântica
            status = "Na Média"
            if z_score > 1.5: status = "Crítico (Alto)"
            elif z_score < -1.5: status = "Excelente (Baixo)"
            
            return SkillResult(
                skill_name="comparativo_mercado",
                success=True,
                data=sanitize_payload({
                    "metrica": metrica,
                    "seu_valor": valor_cliente,
                    "mercado_media": media_mercado,
                    "mercado_melhores_praticas": np.percentile(valores_mercado, 25), # P25 (Top Performance em custos/perda)
                    "percentil_atual": percentil,
                    "z_score": z_score,
                    "diagnostico_curto": status,
                    "distancia_do_lider": valor_cliente - np.percentile(valores_mercado, 10)
                })
            )
        except Exception as e:
            return SkillResult("comparativo_mercado", False, {}, str(e))