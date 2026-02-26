import math
from fastapi import FastAPI, HTTPException
from typing import Dict, Any, List
from .factory_brain import FactoryBrain
from .factory_detective import analyze_factory_health

app = FastAPI(
    title="BenchFlex ML API",
    description="Motor de IA Industrial - Suporte a Agentes LangChain4j"
)

# Inicializa o Cérebro (Carrega modelos XGBoost/Stats)
brain = FactoryBrain()

# --- UTILITÁRIOS ---

def sanitize_json(obj: Any) -> Any:
    """
    Limpeza profunda para garantir compatibilidade com Java/Jackson.
    Converte NaN/Inf em 0.0 para evitar erros de parse no Spring Boot.
    """
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return 0.0
    elif isinstance(obj, dict):
        return {k: sanitize_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_json(v) for v in obj]
    return obj

def extract_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extrai os dados técnicos independentemente da estrutura enviada pela LLM.
    Suporta {'id_maquina': 1} ou {'contexto': {'id_maquina': 1}}
    """
    if "contexto" in payload and isinstance(payload["contexto"], dict):
        return payload["contexto"]
    return payload

# --- ENDPOINTS ---

@app.get("/")
def health_check():
    return {
        "status": "online", 
        "version": "1.1",
        "model_loaded": brain.pipeline is not None
    }

@app.post("/train")
def trigger_training():
    """Força o re-treino do modelo com os dados do Postgres."""
    print("🏋️ [TRAIN] Iniciando re-treinamento solicitado pelo Agente...")
    try:
        result = brain.train()
        print(f"✅ [TRAIN] Sucesso: {result}")
        return result
    except Exception as e:
        print(f"❌ [TRAIN] Falha: {e}")
        raise HTTPException(status_code=500, detail=f"Erro no treinamento: {str(e)}")

@app.post("/predict")
def predict_loss(payload: Dict[str, Any]):
    """
    Endpoint flexível para Predição.
    Aceita campos extras da LLM e foca no processamento do XGBoost.
    """
    print(f"\n📥 [PREDICT] Payload bruto recebido: {payload}")
    
    # Extração inteligente dos dados técnicos
    data = extract_payload(payload)
    
    # Garantia de carregamento do modelo (Lazy Load)
    if brain.pipeline is None:
        brain._load()
        if brain.pipeline is None:
            raise HTTPException(
                status_code=400, 
                detail="Modelo não encontrado. Execute /train primeiro."
            )

    try:
        # Execução no Cérebro (FactoryBrain)
        result = brain.predict(data)
        
        if "error" in result:
            print(f"⚠️ [PREDICT] Erro lógico: {result['error']}")
            raise HTTPException(status_code=400, detail=result["error"])
        
        # Limpeza de tipos de dados para o Java
        clean_result = sanitize_json(result)
        print(f"📤 [PREDICT] Resposta enviada ao Java: {clean_result}")
        
        return clean_result

    except Exception as e:
        print(f"❌ [PREDICT] Erro de execução: {e}")
        raise HTTPException(status_code=500, detail=f"Erro interno no processamento: {str(e)}")

@app.get("/detect/anomalies")
def get_factory_anomalies():
    """Análise estatística profunda de saúde da fábrica (Detective)."""
    print("🕵️ [DETECT] Rodando análise de anomalias (Isolation Forest + Z-Score)...")
    try:
        result = analyze_factory_health()
        return sanitize_json(result)
    except Exception as e:
        print(f"❌ [DETECT] Erro na análise: {e}")
        raise HTTPException(status_code=500, detail=str(e))