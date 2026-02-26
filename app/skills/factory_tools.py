import sys
import os
import json
import pandas as pd

# 1. PRIMEIRO definimos o caminho (Path Fix)
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

if parent_dir not in sys.path:
    sys.path.append(parent_dir)

# 2. DEPOIS importamos o módulo da pasta pai
from database import load_all_factory_data

class FactoryTools:
    def __init__(self):
        # Caminho absoluto para o JSON de insights na raiz
        self.insights_path = os.path.join(parent_dir, "factory_insights.json")
        self.data = None

    def _ensure_data(self):
        """Carregamento Lazy-Loading para eficiência de memória."""
        if self.data is None:
            self.data = load_all_factory_data()

    def get_overview(self):
        """Retorna os principais ofensores e anomalias detectadas."""
        if not os.path.exists(self.insights_path):
            return {"error": "Arquivo de insights não encontrado. Execute o factory_brain primeiro."}
        with open(self.insights_path, "r", encoding='utf-8') as f:
            return json.load(f)

    def analyze_resource_gap(self, recurso_id: int):
        """Calcula o GAP determinístico entre OEE e Qualidade Real."""
        self._ensure_data()
        df_oee = self.data['pcp_irog_geral']
        df_perda = self.data['pcpapperda']
        df_prod = self.data['pcpapproducao']
        
        oee_max = df_oee[df_oee['recurso'] == recurso_id]['perc_oee'].max()
        prod_total = df_prod[df_prod['recurso'] == recurso_id]['peso'].sum()
        perda_total = df_perda[df_perda['recurso'] == recurso_id]['peso'].sum()
        
        # O Prisma: Qualidade baseada na balança
        qualidade_real = ((prod_total - perda_total) / prod_total * 100) if prod_total > 0 else 0
        gap = oee_max - qualidade_real
        
        return {
            "recurso": recurso_id,
            "oee_reportado": f"{oee_max:.2f}%",
            "qualidade_real": f"{qualidade_real:.2f}%",
            "gap_detectado": f"{gap:.2f}%",
            "perda_kg": f"{perda_total:.2f}",
            "status": "Inconsistente" if abs(gap) > 5 else "Integro"
        }
    
    def get_product_diagnose(self, produto_id: str):
        """Identifica quais motivos de perda mais afetam um produto específico."""
        self._ensure_data()
        df_perda = self.data['pcpapperda']
        resumo = df_perda[df_perda['produto'] == str(produto_id)].groupby('motivo_descr')['peso'].sum()
        
        if resumo.empty:
            return {"message": f"Nenhuma perda registrada para o produto {produto_id}."}
            
        return resumo.sort_values(ascending=False).to_dict()

# Bloco de teste local para garantir que a Skill está respondendo
if __name__ == "__main__":
    ft = FactoryTools()
    print("🧪 Testando Overview:", ft.get_overview().keys())
    print("🧪 Testando Recurso 513:", ft.analyze_resource_gap(513))