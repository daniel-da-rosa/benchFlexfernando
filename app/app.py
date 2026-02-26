from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from skills.anomaly_detector import SkillDetectarAnomalias
from skills.root_cause import SkillDiagnosticoFatores
from skills.benchmarker import SkillComparativoMercado
# Mock do DataManager
class DataManagerMock:
    def get_machine_data(self, *args, **kwargs): return pd.DataFrame() # Stub
    def get_product_data(self, *args, **kwargs): return pd.DataFrame() # Stub
    def get_benchmark_data(self, *args, **kwargs): return pd.DataFrame() # Stub

app = FastAPI()
dm = DataManagerMock() # Em prod, isso conecta no Redis/S3

# Instâncias quentes
anomaly_tool = SkillDetectarAnomalias(dm)
root_cause_tool = SkillDiagnosticoFatores(dm)
benchmark_tool = SkillComparativoMercado(dm)

class AnomalyRequest(BaseModel):
    maquina_id: str
    dias: int = 7

@app.post("/skills/detectar-anomalias")
def endpoint_anomalias(req: AnomalyRequest):
    result = anomaly_tool.execute(req.maquina_id, req.dias)
    if not result.success:
        raise HTTPException(status_code=500, detail=result.error)
    return result.to_dict()
