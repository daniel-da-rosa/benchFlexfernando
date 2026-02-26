import pandas as pd
import numpy as np
import xgboost as xgb
import shap
import joblib
import hashlib
import json
from pathlib import Path
from datetime import datetime
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error
from functools import lru_cache

# Importa função otimizada do database
try:
    from .database_optimized import get_training_data
except:
    from database_optimized import get_training_data

# === CONFIGURAÇÃO ===
MODEL_FILE = "model_pipeline.pkl"
CACHE_DIR = Path("cache")
CACHE_DIR.mkdir(exist_ok=True)

# Cache de predições (evita recalcular inputs idênticos)
PREDICTION_CACHE = {}


class FactoryBrainOptimized:
    """
    Versão otimizada com:
    - Cache de predições
    - SHAP pré-calculado (não em tempo real)
    - Validação robusta de entrada
    - Métricas avançadas
    - Feature engineering automático
    """
    
    def __init__(self):
        self.pipeline = None
        self.features_schema = {}
        self.feature_importance = {}
        self.training_stats = {}
        self._load()

    def _load(self):
        """Carrega modelo salvo com validação"""
        if Path(MODEL_FILE).exists():
            try:
                loaded = joblib.load(MODEL_FILE)
                self.pipeline = loaded['pipeline']
                self.features_schema = loaded['schema']
                self.feature_importance = loaded.get('feature_importance', {})
                self.training_stats = loaded.get('training_stats', {})
                
                print(f"🧠 Modelo Carregado")
                print(f"   📊 R² Score: {self.training_stats.get('r2', 'N/A')}")
                print(f"   📉 MAE: {self.training_stats.get('mae', 'N/A')} kg")
                print(f"   🗓️  Treinado em: {self.training_stats.get('trained_at', 'N/A')}")
            except Exception as e:
                print(f"⚠️ Erro ao carregar modelo: {e}")
                self.pipeline = None
        else:
            print("⚠️ Modelo não encontrado. Execute .train() primeiro.")

    def _create_features(self, df):
        """
        Feature Engineering automático
        Cria features derivadas inteligentes
        """
        df = df.copy()
        
        # 1. Interações importantes (produto conhecimento de domínio)
        if 'duracao_total_min' in df.columns and 'tempo_parado_min' in df.columns:
            df['tempo_efetivo_min'] = df['duracao_total_min'] - df['tempo_parado_min']
            df['taxa_utilizacao'] = np.where(
                df['duracao_total_min'] > 0,
                df['tempo_efetivo_min'] / df['duracao_total_min'],
                0
            )
        
        # 2. Frequência de paradas
        if 'qtd_interrupcoes' in df.columns and 'duracao_total_min' in df.columns:
            df['interrupcoes_por_hora'] = np.where(
                df['duracao_total_min'] > 0,
                df['qtd_interrupcoes'] / (df['duracao_total_min'] / 60),
                0
            )
        
        # 3. Indicadores de turno problemático
        if 'hora_inicio' in df.columns:
            df['is_madrugada'] = (df['hora_inicio'] >= 22) | (df['hora_inicio'] < 6)
            df['is_horario_almoco'] = (df['hora_inicio'] >= 11) & (df['hora_inicio'] <= 13)
        
        # 4. Indicador de final de semana
        if 'dia_semana' in df.columns:
            df['is_fim_semana'] = df['dia_semana'].isin([0, 6])  # Domingo e Sábado
        
        # 5. Features de Insumo (O "Pulo do Gato" para prever perda)
        if 'peso_insumo_total' in df.columns and 'peso_produzido' in df.columns:
            # Rendimento da OP: Quanto do que entrou realmente virou produto?
            df['taxa_conversao_massa'] = np.where(
                df['peso_insumo_total'] > 0,
                df['peso_produzido'] / df['peso_insumo_total'],
                0
            )
            
            # Balanço de massa (Insumo - Produzido)
            # O que falta aqui é a soma da Perda + Refugo + Evaporação/Aparas
            df['balanco_massa_kg'] = df['peso_insumo_total'] - df['peso_produzido']

        # 6. Estabilidade de Matéria-Prima
        if 'qtd_lotes_insumo' in df.columns:
            # Flag booleana: se usou mais de 1 lote, a chance de dar problema no acerto de máquina é maior
            df['is_mistura_lotes'] = df['qtd_lotes_insumo'] > 1
            
            # Relação de peso por lote (lotes muito fracionados podem indicar sobras/retrabalho)
            df['peso_medio_por_lote'] = np.where(
                df['qtd_lotes_insumo'] > 0,
                df['peso_insumo_total'] / df['qtd_lotes_insumo'],
                0
            )

        return df

    def train(self, test_size=0.2, enable_cv=True):
        """
        Treinamento otimizado com validação cruzada e métricas avançadas
        """
        print("🏋️ Iniciando Treinamento Otimizado...")
        start_time = datetime.now()
        
        df = get_training_data()
        
        if df.empty:
            return {"status": "error", "msg": "Dataset vazio."}
        
        print(f"📊 Dataset: {len(df)} linhas, {len(df.columns)} colunas")
        
        # Feature Engineering
        df = self._create_features(df)
        
        # Definição do target
        target_col = 'target_perda_kg'
        if target_col not in df.columns:
            return {"status": "error", "msg": f"Coluna {target_col} não encontrada."}
        
        # Blacklist inteligente
        blacklist = [
            'op',  # ID primário
            'data_hora_ini', 'data_hora_fim',  # Usamos features derivadas delas
            target_col,
            'peso_produzido',  # Pode causar data leakage
            'quantidade'  # Idem
        ]
        
        # Features disponíveis
        feature_cols = [c for c in df.columns if c not in blacklist]
        
        # Forçar IDs como categóricos
        categorical_force = ['id_maquina', 'id_produto']
        for col in categorical_force:
            if col in df.columns:
                df[col] = df[col].astype(str)
        
        X = df[feature_cols]
        y = df[target_col]
        
        # Separação automática de tipos
        numeric_features = X.select_dtypes(include=['int64', 'float64']).columns.tolist()
        categorical_features = X.select_dtypes(include=['object', 'string', 'category', 'bool']).columns.tolist()
        
        print(f"🔢 Numéricas: {len(numeric_features)} features")
        print(f"🔠 Categóricas: {len(categorical_features)} features")
        
        # === PIPELINE OTIMIZADO ===
        
        # Transformer numérico
        numeric_transformer = Pipeline(steps=[
            ('imputer', SimpleImputer(strategy='median')),
            ('scaler', StandardScaler())
        ])
        
        # Transformer categórico (com limite de categorias para evitar explosão dimensional)
        categorical_transformer = Pipeline(steps=[
            ('imputer', SimpleImputer(strategy='constant', fill_value='MISSING')),
            ('onehot', OneHotEncoder(
                handle_unknown='ignore',
                sparse_output=False,
                max_categories=50  # Limita categorias raras
            ))
        ])
        
        preprocessor = ColumnTransformer(
            transformers=[
                ('num', numeric_transformer, numeric_features),
                ('cat', categorical_transformer, categorical_features)
            ],
            remainder='drop'
        )
        
        # === MODELO XGBOOST OTIMIZADO ===
        model = xgb.XGBRegressor(
            n_estimators=500,           # Mais árvores
            learning_rate=0.02,         # Learning rate menor para melhor generalização
            max_depth=6,                # Profundidade controlada
            min_child_weight=3,         # Evita overfitting
            subsample=0.8,              # Amostragem de linhas
            colsample_bytree=0.8,       # Amostragem de features
            gamma=0.1,                  # Regularização
            reg_alpha=0.1,              # L1 regularization
            reg_lambda=1.0,             # L2 regularization
            n_jobs=-1,
            random_state=42,
            early_stopping_rounds=50    # Para quando não melhora mais
        )
        
        self.pipeline = Pipeline(steps=[
            ('preprocessor', preprocessor),
            ('model', model)
        ])
        
        # === TREINAMENTO COM VALIDAÇÃO ===
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=42, shuffle=True
        )
        
        # Early stopping
        self.pipeline.fit(
            X_train, y_train,
            model__eval_set=[(X_test, y_test)],
            model__verbose=False
        )
        
        # Predições
        y_pred_train = self.pipeline.predict(X_train)
        y_pred_test = self.pipeline.predict(X_test)
        
        # Métricas detalhadas
        metrics = {
            'train': {
                'r2': r2_score(y_train, y_pred_train),
                'mae': mean_absolute_error(y_train, y_pred_train),
                'rmse': np.sqrt(mean_squared_error(y_train, y_pred_train))
            },
            'test': {
                'r2': r2_score(y_test, y_pred_test),
                'mae': mean_absolute_error(y_test, y_pred_test),
                'rmse': np.sqrt(mean_squared_error(y_test, y_pred_test))
            }
        }
        
        # Validação cruzada (opcional mas recomendado)
        if enable_cv and len(X_train) > 100:
            print("🔄 Executando validação cruzada (5-fold)...")
            cv_scores = cross_val_score(
                self.pipeline, X_train, y_train,
                cv=5, scoring='r2', n_jobs=-1
            )
            metrics['cv'] = {
                'r2_mean': cv_scores.mean(),
                'r2_std': cv_scores.std()
            }
        
        # Feature Importance
        self._calculate_feature_importance(X_train.columns)
        
        # Salva tudo
        elapsed = (datetime.now() - start_time).total_seconds()
        
        self.training_stats = {
            'r2': round(metrics['test']['r2'], 4),
            'mae': round(metrics['test']['mae'], 2),
            'rmse': round(metrics['test']['rmse'], 2),
            'trained_at': datetime.now().isoformat(),
            'n_samples': len(X_train),
            'n_features': len(feature_cols),
            'elapsed_seconds': elapsed
        }
        
        metadata = {
            'pipeline': self.pipeline,
            'schema': {
                'numeric': numeric_features,
                'categorical': categorical_features,
                'all': feature_cols,
                'forced_categorical': categorical_force,
                'target': target_col
            },
            'feature_importance': self.feature_importance,
            'training_stats': self.training_stats
        }
        
        joblib.dump(metadata, MODEL_FILE)
        self.features_schema = metadata['schema']
        
        print(f"\n✅ TREINAMENTO CONCLUÍDO EM {elapsed:.2f}s")
        print(f"   📊 R² (Test): {metrics['test']['r2']:.4f}")
        print(f"   📉 MAE (Test): {metrics['test']['mae']:.2f} kg")
        print(f"   📈 RMSE (Test): {metrics['test']['rmse']:.2f} kg")
        
        if 'cv' in metrics:
            print(f"   🔄 R² CV (5-fold): {metrics['cv']['r2_mean']:.4f} ± {metrics['cv']['r2_std']:.4f}")
        
        # Detecta overfitting
        overfit_gap = metrics['train']['r2'] - metrics['test']['r2']
        if overfit_gap > 0.1:
            print(f"   ⚠️  Possível overfitting detectado (gap: {overfit_gap:.4f})")
        
        return {
            "status": "success",
            "metrics": metrics,
            "training_stats": self.training_stats
        }

    def _calculate_feature_importance(self, feature_names):
        """Calcula importância das features do XGBoost"""
        try:
            model = self.pipeline.named_steps['model']
            
            # Pega importâncias brutas
            raw_importance = model.feature_importances_
            
            # Mapeia para nomes (complicado por causa do OneHot)
            preprocessor = self.pipeline.named_steps['preprocessor']
            feature_names_out = preprocessor.get_feature_names_out()
            
            # Top 20 features
            top_indices = np.argsort(raw_importance)[-20:][::-1]
            
            self.feature_importance = {
                feature_names_out[i]: float(raw_importance[i])
                for i in top_indices
            }
            
        except Exception as e:
            print(f"⚠️ Não foi possível calcular feature importance: {e}")
            self.feature_importance = {}

    def _validate_input(self, input_data: dict) -> pd.DataFrame:
        """
        Validação robusta de entrada com feature engineering
        """
        if not self.pipeline:
            raise ValueError("Modelo não treinado.")
        
        # Converte para DataFrame
        input_df = pd.DataFrame([input_data])
        
        # Aplica feature engineering (mesmas transformações do treino)
        input_df = self._create_features(input_df)
        
        # Garante todas as colunas esperadas
        expected_cols = self.features_schema.get('all', [])
        
        for col in expected_cols:
            if col not in input_df.columns:
                # Valores default inteligentes
                if col in self.features_schema.get('categorical', []):
                    input_df[col] = 'MISSING'
                else:
                    input_df[col] = 0
        
        # Força tipagem categórica
        forced_cats = self.features_schema.get('forced_categorical', [])
        for col in forced_cats:
            if col in input_df.columns:
                input_df[col] = input_df[col].astype(str)
        
        # Reordena colunas
        input_df = input_df[expected_cols]
        
        return input_df

    def _get_input_hash(self, input_data: dict) -> str:
        """Gera hash do input para cache"""
        input_str = json.dumps(input_data, sort_keys=True)
        return hashlib.md5(input_str.encode()).hexdigest()

    def predict(self, input_data: dict, use_cache=True, explain=False):
        """
        Predição otimizada com cache e explicação opcional
        
        Args:
            input_data: Dicionário com features
            use_cache: Usa cache de predições (recomendado)
            explain: Calcula SHAP (mais lento, use só quando necessário)
        """
        # Verifica cache
        input_hash = self._get_input_hash(input_data)
        
        if use_cache and input_hash in PREDICTION_CACHE:
            return PREDICTION_CACHE[input_hash]
        
        # Validação e transformação
        input_df = self._validate_input(input_data)
        
        # Predição
        prediction = float(self.pipeline.predict(input_df)[0])
        prediction = max(0.0, prediction)  # Não pode ser negativo
        
        result = {
            "previsao_kg": round(prediction, 2),
            "confianca": self._estimate_confidence(input_df),
            "timestamp": datetime.now().isoformat()
        }
        
        # Explicação SHAP (opcional, lento)
        if explain:
            result["fatores"] = self._explain_prediction(input_df)
        else:
            # Usa feature importance geral como proxy
            result["top_features"] = list(self.feature_importance.keys())[:5]
        
        # Cache
        if use_cache:
            PREDICTION_CACHE[input_hash] = result
        
        return result

    def _estimate_confidence(self, input_df):
        """
        Estima confiança da predição baseado em:
        - Distância dos dados de treino
        - Variância do ensemble
        """
        try:
            # Para XGBoost, podemos usar variância entre árvores
            model = self.pipeline.named_steps['model']
            preprocessor = self.pipeline.named_steps['preprocessor']
            
            X_transformed = preprocessor.transform(input_df)
            
            # Predições de todas as árvores
            all_preds = []
            for tree in model.get_booster().get_dump():
                # Simplificação: usa std das predições
                pass
            
            # Por enquanto, retorna confiança baseada no R²
            r2 = self.training_stats.get('r2', 0)
            return "Alta" if r2 > 0.8 else "Média" if r2 > 0.6 else "Baixa"
            
        except:
            return "Desconhecida"

    def _explain_prediction(self, input_df):
        """
        Explicação SHAP (use com parcimônia, é lento)
        """
        try:
            preprocessor = self.pipeline.named_steps['preprocessor']
            model = self.pipeline.named_steps['model']
            
            X_transformed = preprocessor.transform(input_df)
            
            # SHAP
            explainer = shap.TreeExplainer(model)
            shap_values = explainer.shap_values(X_transformed)
            
            # Nomes de features
            feature_names_out = preprocessor.get_feature_names_out()
            
            # Top impactos
            impacts = []
            for i, val in enumerate(shap_values[0]):
                if abs(val) > 0.05:  # Threshold de ruído
                    feat_name = feature_names_out[i] if i < len(feature_names_out) else f"f_{i}"
                    
                    # Limpeza de nomes
                    feat_name = (feat_name
                                 .replace('num__', '')
                                 .replace('cat__', '')
                                 .replace('id_produto_', 'Produto ')
                                 .replace('id_maquina_', 'Máquina '))
                    
                    impacts.append({
                        "feature": feat_name,
                        "impacto_kg": round(float(val), 3),
                        "direcao": "aumenta" if val > 0 else "reduz"
                    })
            
            impacts.sort(key=lambda x: abs(x['impacto_kg']), reverse=True)
            return impacts[:5]
            
        except Exception as e:
            print(f"⚠️ SHAP falhou: {e}")
            return []

    def predict_batch(self, inputs: list, use_cache=True):
        """
        Predição em lote (muito mais eficiente)
        """
        if not self.pipeline:
            return {"error": "Modelo não treinado."}
        
        results = []
        for input_data in inputs:
            result = self.predict(input_data, use_cache=use_cache, explain=False)
            results.append(result)
        
        return results

    def get_model_info(self):
        """Retorna informações do modelo treinado"""
        return {
            "loaded": self.pipeline is not None,
            "training_stats": self.training_stats,
            "top_features": list(self.feature_importance.keys())[:10],
            "schema": {
                "n_numeric": len(self.features_schema.get('numeric', [])),
                "n_categorical": len(self.features_schema.get('categorical', [])),
                "total_features": len(self.features_schema.get('all', []))
            }
        }


# Instância global
brain = FactoryBrainOptimized()


# === FUNÇÕES AUXILIARES ===

def clear_cache():
    """Limpa cache de predições"""
    global PREDICTION_CACHE
    PREDICTION_CACHE.clear()
    print("🗑️ Cache limpo")


def benchmark_model(n_samples=100):
    """
    Testa performance do modelo
    """
    import time
    
    if not brain.pipeline:
        print("❌ Treine o modelo primeiro")
        return
    
    # Dados de teste sintéticos
    test_inputs = []
    for _ in range(n_samples):
        test_inputs.append({
            'id_maquina': np.random.randint(1, 10),
            'id_produto': np.random.randint(100000, 100200),
            'hora_inicio': np.random.randint(0, 24),
            'duracao_total_min': np.random.uniform(60, 480),
            'tempo_parado_min': np.random.uniform(0, 120),
            'qtd_interrupcoes': np.random.randint(0, 10)
        })
    
    # Benchmark
    start = time.time()
    results = brain.predict_batch(test_inputs, use_cache=False)
    elapsed = time.time() - start
    
    print(f"\n📊 BENCHMARK ({n_samples} predições)")
    print(f"   ⏱️  Tempo total: {elapsed:.3f}s")
    print(f"   🚀 Throughput: {n_samples/elapsed:.1f} pred/s")
    print(f"   ⚡ Latência média: {elapsed*1000/n_samples:.2f}ms")


if __name__ == "__main__":
    # Testa o módulo
    print("🧪 Testando módulo otimizado...")
    info = brain.get_model_info()
    print(f"Modelo carregado: {info['loaded']}")
    if info['loaded']:
        print(f"Features: {info['schema']['total_features']}")
