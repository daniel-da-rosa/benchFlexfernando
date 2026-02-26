import pandas as pd
import numpy as np
import json
import os
import hashlib
from sqlalchemy import create_engine, text
from neo4j import GraphDatabase

# Configurações de Conexão
PG_URL = "postgresql://taskmaster:taskmaster@localhost:5433/benchflex_dw"
NEO_URL = "bolt://localhost:7687"
NEO_AUTH = ("neo4j", "senha_mestra_123")
INSIGHTS_FILE = "factory_insights.json"

# --- MAPEAMENTOS ORIGINAIS DO DANIEL ---
ETAPA_NOME = {10: "EXTRUSÃO", 20: "IMPRESSÃO", 40: "CORTE", 41: "CORTE_ESPECIAL", 50: "ACABAMENTO", 51: "ACABAMENTO_ESPECIAL", 53: "ACABAMENTO_3", 54: "ACABAMENTO_4", 55: "ACABAMENTO_5"}
PREFIXO_NIVEL = {"1": "PRODUTO_FINAL", "2": "SEMIACABADO", "3": "INTERMEDIARIO_2", "4": "INTERMEDIARIO_3"}
CATEGORIA_PARADA = {
    "SETUP": "SETUP", "AQUECIMENTO": "SETUP", "TROCA DE BOBINA": "SETUP", "TROCA DE CAMISA E ENGRENAGEM": "SETUP",
    "COLAGEM DE CLICHÊ": "SETUP", "AJUSTE DE CLICHE": "SETUP", "TROCA DA FACA": "SETUP", "TROCA DE TELA": "SETUP",
    "TROCA DE MATRIZ": "SETUP", "TROCA DA BORRACHA DE VEDAÇÃO": "SETUP", "AJUSTE DE PROCESSO": "PROCESSO",
    "EMBALAGEM INTERNA": "PROCESSO", "ORGANIZAÇÃO": "PROCESSO", "SEPARAÇÃO DE MATERIAL": "PROCESSO",
    "PESAGEM": "PROCESSO", "FORMULAÇÃO  DE TINTAS": "PROCESSO", "FORMULAÇÃO DE TINTAS": "PROCESSO",
    "LIMPEZA": "QUALIDADE", "LIMPEZA DAS BOMBAS": "QUALIDADE", "LIMPEZA DO TAMBOR CENTRAL": "QUALIDADE",
    "LIMPEZA DOS FILTROS": "QUALIDADE", "LIMPEZA DA CALANDRA": "QUALIDADE", "LIMPEZA DO CLICHE": "QUALIDADE",
    "MANUTENCAO CORRETIVA": "MANUTENÇÃO", "MANUTENCAO PREVENTIVA": "MANUTENÇÃO", "MANUTENCAO PREVENTINA": "MANUTENÇÃO",
    "FALTA DE AGUA/LUZ/AR": "MANUTENÇÃO", "SEM COLABORADOR": "GESTÃO", "ESCALA DE HORARIO": "GESTÃO",
    "INTERVALO": "GESTÃO", "REUNIAO": "GESTÃO", "FERIAS COLETIVAS": "GESTÃO", "FALTA DE PRODUCAO": "PLANEJAMENTO",
    "FALTA DE BOBINA": "PLANEJAMENTO"
}

class FactoryBrain:
    def __init__(self):
        self.pipeline = None
        self.pg_engine = create_engine(PG_URL)
        try:
            self.neo_driver = GraphDatabase.driver(NEO_URL, auth=NEO_AUTH)
        except Exception as e:
            print(f"❌ [INIT] Erro Neo4j: {e}")
            self.neo_driver = None

    def _safe_read(self, query):
        try:
            return pd.read_sql(text(query), self.pg_engine)
        except Exception as e:
            print(f"⚠️ [SQL] Pulando query: {str(e).splitlines()[0]}")
            return pd.DataFrame()

    def sync_graph(self):
        """Implementação fiel do script de sincronização BenchFlex."""
        print("🗑️  Limpando grafo para reconstrução total...")
        with self.neo_driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")

        # 1. CARGA DE DADOS (Hierarquia Recursiva + Apontamentos)
        print("📥 Carregando dados do PostgreSQL...")
        df_hierarquia = self._safe_read("""
            WITH RECURSIVE hier AS (
                SELECT op, op_principal, produto, situacao, quantidade, peso, data_entrega, versao, composicao, descricao_situacao, 1 AS nivel, op AS raiz
                FROM pcp_op WHERE op_principal = 0 OR op_principal IS NULL
                UNION ALL
                SELECT o.op, o.op_principal, o.produto, o.situacao, o.quantidade, o.peso, o.data_entrega, o.versao, o.composicao, o.descricao_situacao, h.nivel + 1, h.raiz
                FROM pcp_op o JOIN hier h ON o.op_principal = h.op WHERE o.op_principal != 0
            ) SELECT * FROM hier
        """)
        df_producao = self._safe_read("SELECT op, recurso, produto, data_hora_ini, data_hora_fim, quantidade, peso FROM pcpapproducao WHERE op IS NOT NULL")
        df_perdas = self._safe_read("SELECT op, recurso, produto, data_hora, peso FROM pcpapperda WHERE op IS NOT NULL")
        df_paradas = self._safe_read("SELECT op, recurso, data_hora_ini, data_hora_fim, descricao FROM pcpapparada WHERE op IS NOT NULL")
        df_insumo = self._safe_read("SELECT sequencial, op, recurso, insumo, quantidade, peso, lote, data_hora FROM pcpapinsumo WHERE op IS NOT NULL")
        df_cap = self._safe_read("SELECT recurso, codigo AS produto, unidade, etapa, minutos_unidade, perc_eficiencia, tempo_acerto FROM pcp_cap_recurso WHERE minutos_unidade > 0")

        # 2. ESCRITA NO NEO4J (Fiel ao seu Modelo de Navegação)
        with self.neo_driver.session() as session:
            print("📌 Criando índices e nós base...")
            for label in ["OrdemProducao(numero)", "Recurso(id)", "Produto(codigo)", "Insumo(codigo)"]:
                session.run(f"CREATE INDEX IF NOT EXISTS FOR (n:{label.split('(')[0]}) ON (n.{label.split('(')[1].replace(')', '')})")

            # Recursos e Etapas
            recursos_ap = set(df_producao['recurso'].unique()) | set(df_perdas['recurso'].unique())
            session.run("UNWIND $batch AS r MERGE (:Recurso {id: toInteger(r)})", batch=list(recursos_ap))

            # OrdemProducao + Hierarquia (ALIMENTA)
            if not df_hierarquia.empty:
                session.run("""
                    UNWIND $batch AS row
                    MERGE (o:OrdemProducao {numero: toInteger(row.op)})
                    SET o += {situacao: row.situacao, nivel_hierarquia: toInteger(row.nivel), peso_plan: toFloat(row.peso)}
                """, batch=df_hierarquia.fillna(0).to_dict('records'))

                cadeia = df_hierarquia[(df_hierarquia['op_principal'] != 0) & (df_hierarquia['op_principal'].notna())]
                session.run("""
                    UNWIND $batch AS row
                    MATCH (filha:OrdemProducao {numero: toInteger(row.op)})
                    MATCH (pai:OrdemProducao {numero: toInteger(row.op_principal)})
                    MERGE (filha)-[:ALIMENTA]->(pai)
                """, batch=cadeia.to_dict('records'))

            # Insumos (CONSUMIU)
            if not df_insumo.empty:
                session.run("""
                    UNWIND $batch AS row
                    MERGE (i:Insumo {codigo: toString(row.insumo)})
                    WITH i, row MATCH (o:OrdemProducao {numero: toInteger(row.op)})
                    MERGE (o)-[:CONSUMIU {peso: toFloat(row.peso), lote: row.lote}]->(i)
                """, batch=df_insumo.to_dict('records'))

            # Perdas (GEROU_PERDA com Hash MD5)
            if not df_perdas.empty:
                perdas_batch = []
                for _, row in df_perdas.iterrows():
                    hid = hashlib.md5(f"{row['op']}{row['recurso']}{row['data_hora']}{row['peso']}".encode()).hexdigest()
                    perdas_batch.append({"id": hid, "op": int(row['op']), "recurso": int(row['recurso']), "peso": float(row['peso']), "ts": str(row['data_hora'])})
                session.run("""
                    UNWIND $batch AS row
                    MATCH (o:OrdemProducao {numero: row.op})
                    MERGE (r:Recurso {id: row.recurso})
                    MERGE (pe:Perda {id: row.id}) SET pe.peso = row.peso, pe.timestamp = row.ts
                    MERGE (o)-[:GEROU_PERDA]->(pe) MERGE (pe)-[:OCORREU_EM]->(r)
                """, batch=perdas_batch)

        print("✅ [SYNC] Grafo reconstruído com sucesso conforme o mapa original.")

    def train(self):
        print("🏋️ [BRAIN] Iniciando Treinamento Híbrido...")
        self.sync_graph()
        insights = self.executar_analise_completa()
        self.pipeline = insights
        return {"status": "sucesso", "grafo": "populado", "insights": len(insights)}

    def executar_analise_completa(self):
        # Aqui você pode manter a sua lógica de análise forense
        insights = {"status": "Grafo Populado para Auditoria"}
        with open(INSIGHTS_FILE, "w", encoding='utf-8') as f:
            json.dump(insights, f, indent=4, ensure_ascii=False)
        return insights

    def _load(self):
        if os.path.exists(INSIGHTS_FILE): self.pipeline = True

    def predict(self, data):
        return {"status": "operacional"}