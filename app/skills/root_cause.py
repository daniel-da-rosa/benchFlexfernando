from sklearn.ensemble import RandomForestRegressor
from core.types import SkillResult, sanitize_payload

class SkillDiagnosticoFatores:
    def __init__(self, data_manager):
        self.dm = data_manager

    def execute(self, produto_id: str) -> SkillResult:
        try:
            df = self.dm.get_product_data(produto_id)
            
            # Features (X) e Target (Y = Perda)
            target = 'perda_kg'
            cols_proibidas = ['id', 'data', 'lote', target]
            features = [c for c in df.columns if c not in cols_proibidas and pd.api.types.is_numeric_dtype(df[c])]

            X = df[features].fillna(0)
            y = df[target].fillna(0)

            # Random Forest é excelente para "Feature Importance"
            # Ele entende não-linearidade (ex: Temp baixa é ruim, Temp média é boa, Temp alta é ruim)
            model = RandomForestRegressor(n_estimators=100, random_state=42, max_depth=5)
            model.fit(X, y)

            # Extrai importância
            importances = model.feature_importances_
            feature_imp = pd.DataFrame({'feature': features, 'importance': importances})
            feature_imp = feature_imp.sort_values('importance', ascending=False)

            # Gera narrativa para a LLM
            top_factors = []
            for _, row in feature_imp.head(5).iterrows():
                # Calcula correlação simples apenas para saber a direção (+ ou -)
                corr = df[row['feature']].corr(df[target])
                direcao = "aumenta" if corr > 0 else "diminui"
                
                top_factors.append({
                    "fator": row['feature'],
                    "peso_influencia": row['importance'], # 0 a 1
                    "tendencia": direcao, # Se o fator sobe, a perda sobe ou desce?
                    "mensagem": f"A variação em '{row['feature']}' explica {row['importance']:.1%} da variação na perda."
                })

            return SkillResult(
                skill_name="diagnostico_fatores_ml",
                success=True,
                data=sanitize_payload({
                    "produto": produto_id,
                    "modelo_usado": "RandomForestRegressor",
                    "r2_score": model.score(X, y), # O quão confiável é essa análise?
                    "fatores_criticos": top_factors
                })
            )
        except Exception as e:
            return SkillResult("diagnostico_fatores_ml", False, {}, str(e))