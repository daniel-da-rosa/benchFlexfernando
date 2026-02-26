import pandas as pd
import numpy as np
import xgboost as xgb
import shap
import joblib
import os
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.metrics import r2_score, mean_absolute_error
from app.database import get_training_data

MODEL_FILE = "model_pipeline.pkl"
STATS_FILE = "factory_stats.pkl"

class FactoryBrain:
    def __init__(self):
        self.pipeline = None
        self.features_schema = {} 
        self.stats = {}
        self._load()

    def _load(self):
        # Carrega Modelo
        if os.path.exists(MODEL_FILE):
            try:
                loaded = joblib.load(MODEL_FILE)
                self.pipeline = loaded['pipeline']
                self.features_schema = loaded['schema']
            except Exception as e:
                print(f"⚠️ Erro ao carregar modelo: {e}")
        
        # Carrega Estatísticas (Benchmarking)
        if os.path.exists(STATS_FILE):
            try:
                self.stats = joblib.load(STATS_FILE)
                print("📊 Estatísticas de Comparação Carregadas.")
            except Exception as e:
                print(f"⚠️ Erro ao carregar estatísticas: {e}")

    def _create_features(self, df):
        """Feature Engineering: Cria o conhecimento de domínio industrial"""
        df = df.copy()
        
        # 1. Balanço de Massa e Rendimento
        if 'peso_insumo_total' in df.columns and 'peso_produzido' in df.columns:
            df['taxa_conversao'] = np.where(
                df['peso_insumo_total'] > 0,
                df['peso_produzido'] / df['peso_insumo_total'],
                0
            )
            df['balanco_massa_kg'] = df['peso_insumo_total'] - df['peso_produzido']

        # 2. Estabilidade de Matéria-Prima
        if 'qtd_lotes_insumo' in df.columns:
            df['is_mistura_lotes'] = (df['qtd_lotes_insumo'] > 1).astype(int) # Melhor converter bool para int no XGBoost

        return df

    def train(self):
        print("🏋️ Treinando e Gerando Benchmarks...")
        df = get_training_data()
        
        if df.empty: return {"status": "error", "msg": "Sem dados."}

        df = self._create_features(df)

        # --- 1. GERAÇÃO DE ESTATÍSTICAS COMPARATIVAS ---
        best_machines = df.groupby(['id_produto', 'id_maquina'])['target_perda_kg'].agg(['mean', 'count']).reset_index()
        best_machines = best_machines[best_machines['count'] >= 5]
        
        best_hours = df.groupby('hora_inicio')['target_perda_kg'].mean().to_dict()
        product_benchmarks = df.groupby('id_produto')['target_perda_kg'].mean().to_dict()

        self.stats = {
            'machines': best_machines,
            'hours': best_hours,      
            'products': product_benchmarks 
        }
        joblib.dump(self.stats, STATS_FILE)

        # --- 2. PIPELINE DE ML  ---
        cols_categoricas_obrigatorias = ['id_maquina', 'id_produto']
        for col in cols_categoricas_obrigatorias:
            if col in df.columns: df[col] = df[col].astype(str)

        target_col = 'target_perda_kg'
        blacklist = ['op', 'data_hora_ini', 'data_hora_fim', target_col, 'peso_produzido']
        feature_cols = [c for c in df.columns if c not in blacklist]
        
        X = df[feature_cols]
        y = df[target_col]

        numeric_features = X.select_dtypes(include=['int64', 'float64', 'int32']).columns.tolist()
        categorical_features = X.select_dtypes(include=['object', 'string', 'category']).columns.tolist()

        numeric_transformer = Pipeline(steps=[
            ('imputer', SimpleImputer(strategy='median')),
            ('scaler', StandardScaler())
        ])

        categorical_transformer = Pipeline(steps=[
            ('imputer', SimpleImputer(strategy='constant', fill_value='MISSING')),
            ('onehot', OneHotEncoder(handle_unknown='ignore', sparse_output=False))
        ])

        preprocessor = ColumnTransformer(
            transformers=[
                ('num', numeric_transformer, numeric_features),
                ('cat', categorical_transformer, categorical_features)
            ])

        model = xgb.XGBRegressor(
            n_estimators=300, learning_rate=0.03, max_depth=7, n_jobs=-1, random_state=42
        )

        self.pipeline = Pipeline(steps=[('preprocessor', preprocessor), ('model', model)])
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        self.pipeline.fit(X_train, y_train)
        
        metadata = {
            'pipeline': self.pipeline,
            'schema': {
                'numeric': numeric_features,
                'categorical': categorical_features,
                'all': feature_cols,
                'forced_categorical': cols_categoricas_obrigatorias
            }
        }
        joblib.dump(metadata, MODEL_FILE)
        self.features_schema = metadata['schema']
        
        return {"status": "success", "benchmarks_generated": True}

    def predict(self, input_data: dict):
        if not self.pipeline: return {"error": "Treine primeiro."}
        
        # --- 1. PREDIÇÃO ML ---
        input_df = pd.DataFrame([input_data])
        input_df = self._create_features(input_df)
        
        expected_cols = self.features_schema.get('all', [])
        for col in expected_cols:
            if col not in input_df.columns: input_df[col] = 0
        
        forced_cats = self.features_schema.get('forced_categorical', [])
        for col in forced_cats:
            if col in input_df.columns: input_df[col] = input_df[col].astype(str)
                
        input_df = input_df[expected_cols]
        prediction = max(0.0, float(self.pipeline.predict(input_df)[0]))

        # --- 2. ANÁLISE COMPARATIVA ---
        prod_id = input_data.get('id_produto')
        
        comparativo = {
            "media_historica_produto": 0.0,
            "melhor_maquina": None,
            "diferenca_percentual": 0.0,
            "ranking_maquinas": []
        }

        if self.stats:
            try:
                avg_hist = self.stats['products'].get(prod_id, 0.0)
                if avg_hist == 0.0: avg_hist = self.stats['products'].get(str(prod_id), 0.0)
                comparativo['media_historica_produto'] = round(avg_hist, 2)
            except: pass

            df_maq = self.stats['machines']
            maqs_prod = df_maq[df_maq['id_produto'].isin([prod_id, str(prod_id)])].sort_values('mean')
            
            if not maqs_prod.empty:
                best_row = maqs_prod.iloc[0]
                comparativo['melhor_maquina'] = str(best_row['id_maquina'])
                comparativo['melhor_maquina_perda'] = round(best_row['mean'], 2)
                
                top3 = []
                for _, row in maqs_prod.head(3).iterrows():
                    top3.append({
                        "maquina": str(row['id_maquina']),
                        "perda_media": round(row['mean'], 2)
                    })
                comparativo['ranking_maquinas'] = top3

            if comparativo['media_historica_produto'] > 0:
                diff = ((prediction - comparativo['media_historica_produto']) / comparativo['media_historica_produto']) * 100
                comparativo['diferenca_percentual'] = round(diff, 1)

        # --- 3. SHAP (Fatores de Influência) ---
        reasons = [] 
        try:
            # Extrai os componentes do pipeline
            preprocessor = self.pipeline.named_steps['preprocessor']
            xgb_model = self.pipeline.named_steps['model']
            
            # Transforma os dados de entrada
            X_transformed = preprocessor.transform(input_df)
            
            # Calcula SHAP values
            explainer = shap.TreeExplainer(xgb_model)
            shap_vals = explainer.shap_values(X_transformed)[0] 
            
            # Recupera os nomes das colunas categóricas geradas pelo OneHotEncoder
            cat_encoder = preprocessor.named_transformers_['cat'].named_steps['onehot']
            cat_features_out = cat_encoder.get_feature_names_out(self.features_schema['categorical'])
            
            # Concatena numéricas com as novas colunas categóricas
            all_feature_names = self.features_schema['numeric'] + list(cat_features_out)
            
            # Associa os valores calculados aos nomes das features
            for val, name in zip(shap_vals, all_feature_names):
                if abs(val) > 0.1: # Ignora impactos irrelevantes para manter o JSON limpo
                    # Melhora a legibilidade do nome da feature
                    clean_name = name.replace('id_maquina_', 'Máquina ').replace('id_produto_', 'Produto ')
                    reasons.append({
                        "feature": clean_name,
                        "impacto_kg": round(float(val), 2)
                    })
                    
            # Ordena pelos maiores impactos (tanto positivos quanto negativos)
            reasons.sort(key=lambda x: abs(x['impacto_kg']), reverse=True)
            
        except Exception as e:
            print(f"⚠️ Erro ao calcular SHAP no Pipeline: {e}")

        return {
            "previsao_kg": round(prediction, 2),
            "comparativo": comparativo,
            "fatores": reasons[:5] # Retorna apenas o Top 5
        }

brain = FactoryBrain()

# ==============================================================================
# EXECUÇÃO PELO TERMINAL (TESTE)
# ==============================================================================
if __name__ == "__main__":
    print("\n🚀 Iniciando rotina de treinamento pelo terminal...\n")
    
    # Executa o treinamento e salva os arquivos .pkl
    resultado = brain.train()
    
    print(f"\n✅ Status final: {resultado}")
    
    # Fazendo uma previsão de teste (Mock) simulando uma chamada da API
    if resultado.get("status") == "success":
        print("\n🔮 Testando uma previsão de perda...")
        teste_input = {
            "id_produto": "200214",  # Código de um produto que sabemos que existe
            "id_maquina": "105",     # Máquina real
            "hora_inicio": 14        # Produção às 14h
        }
        previsao = brain.predict(teste_input)
        import json
        print(json.dumps(previsao, indent=2, ensure_ascii=False))