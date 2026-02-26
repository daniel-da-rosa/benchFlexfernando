"""
BenchFlex Intelligence — MCP Server
Analista de Fábrica Sênior: Auditoria Forense + Machine Learning

ARQUITETURA:
  Neo4j   → GPS de navegação (relações, cadeias, rastreabilidade)
  Postgres → Fonte da verdade (todos os números, KPIs, métricas)
"""

import sys
import os
import httpx
import json
import pandas as pd
from sqlalchemy import create_engine, text
from mcp.server.fastmcp import FastMCP
from neo4j import GraphDatabase

# ==============================================================================
# PATHS
# ==============================================================================

base_path = os.path.dirname(os.path.abspath(__file__))
skills_path = os.path.join(base_path, "app", "skills")

if skills_path not in sys.path:
    sys.path.append(skills_path)

try:
    from factory_tools import FactoryTools
except ModuleNotFoundError:
    print(f"Erro: 'factory_tools.py' não encontrado em: {skills_path}")
    sys.exit(1)

# ==============================================================================
# CONEXÕES
# ==============================================================================

DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5433/benchflex_dw"
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

API_URL = "http://localhost:8000"

NEO_URL = "bolt://localhost:7687"
NEO_AUTH = ("neo4j", "senha_mestra_123")
driver = GraphDatabase.driver(NEO_URL, auth=NEO_AUTH)

tools_forense = FactoryTools()

# ==============================================================================
# TABELAS VÁLIDAS — usadas na validação interna de SQL
# ==============================================================================

TABELAS_VALIDAS = {
    "pcp_op_recurso",
    "pcp_op",
    "pcp_cap_recurso",
    "pcp_ficha",
    "pcpapproducao",
    "pcpapperda",
    "pcpapparada",
    "pcpapinsumo",
    "vw_dataset_ml",
}

# ==============================================================================
# MCP — DEFINIÇÃO DO SERVIDOR
# ==============================================================================

mcp = FastMCP(
    "BenchFlex-Intelligence",
    instructions="""
    Você é um Analista de Fábrica Sênior focado em Auditoria Forense e Machine Learning.

    ════════════════════════════════════════════
    ARQUITETURA DE DADOS — REGRA FUNDAMENTAL
    ════════════════════════════════════════════
    Neo4j   = GPS de NAVEGAÇÃO.
              Use para: identificar cadeias de OPs, relações entre recursos,
              rastreabilidade de origem, contexto e caminho de investigação.
              NUNCA use atributos de nós como métricas — quantidade_real,
              peso_real e similares são metadados de contexto, não apontamentos.

    Postgres = FONTE DA VERDADE.
               Use para: todos os números, KPIs, volumes, pesos, tempos,
               perdas e qualquer métrica quantitativa.

    ════════════════════════════════════════════
    FLUXO OBRIGATÓRIO DE ANÁLISE
    ════════════════════════════════════════════
    0. INÍCIO DE SESSÃO → chame 'iniciar_sessao_analise' SEMPRE primeiro.
    1. NAVEGAÇÃO       → Neo4j: identifique OPs, produtos e recursos.
    2. MÉTRICAS        → Postgres: busque os números reais.
    3. DIAGNÓSTICO     → Use 'analisar_performance_op' e 'auditoria_detalhada_recurso'.
    4. SQL AVANÇADO    → 'executar_query_sql' apenas para casos não cobertos.
                         Valide o schema com 'listar_esquema_banco' se incerto.

    ════════════════════════════════════════════
    TABELAS POSTGRES VÁLIDAS
    ════════════════════════════════════════════
    pcpapproducao   → apontamentos de produção (fonte primária de peso/quantidade)
    pcpapperda      → apontamentos de perda
    pcpapparada     → paradas registradas
    pcpapinsumo     → insumos consumidos
    pcp_op_recurso  → planejamento de OP por recurso
    pcp_op          → cadastro de OPs
    pcp_cap_recurso → capacidade e ritmo padrão por recurso/produto
    pcp_ficha       → ficha técnica de produto
    vw_dataset_ml   → dataset preparado para ML

    TABELAS INEXISTENTES (nunca use): fato_perda, dim_recurso, fato_producao
    """
)

# ==============================================================================
# HELPERS INTERNOS
# ==============================================================================

def _neo4j_query(cypher: str, params: dict = None) -> list[dict]:
    """Executa Cypher read-only e retorna lista de dicts."""
    with driver.session() as session:
        result = session.run(cypher, **(params or {}))
        return [dict(r) for r in result]


def _sql_query(sql: str) -> pd.DataFrame:
    """Executa SQL SELECT e retorna DataFrame."""
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn)


def _validar_tabelas_sql(sql: str) -> list[str]:
    """Retorna lista de tabelas referenciadas no SQL que não existem no schema."""
    import re
    tokens = re.findall(r'\bFROM\s+(\w+)|\bJOIN\s+(\w+)', sql.upper())
    referenciadas = {t for pair in tokens for t in pair if t}
    return sorted(referenciadas - {t.upper() for t in TABELAS_VALIDAS})


# ==============================================================================
# TOOL 0 — INICIALIZAÇÃO OBRIGATÓRIA DE SESSÃO
# ==============================================================================

@mcp.tool()
def iniciar_sessao_analise() -> dict:
    """
    ⚠️  CHAME ESTA TOOL SEMPRE ANTES DE QUALQUER OUTRA NA SESSÃO.

    Carrega o contexto operacional da fábrica (Gêmeo Digital) e retorna
    as regras de arquitetura ativas. Sem esta chamada, a sessão não tem
    contexto sobre a estrutura produtiva e os dados podem ser mal interpretados.

    Retorna: contexto da fábrica + confirmação das regras de fluxo.
    """
    # Contexto do Gêmeo Digital
    try:
        registros = _neo4j_query("MATCH (c:ContextoFabrica) RETURN properties(c) AS ctx")
        contexto = registros[0]["ctx"] if registros else {"aviso": "Nó ContextoFabrica não encontrado."}
    except Exception as e:
        contexto = {"erro": str(e)}

    return {
        "status": "sessao_iniciada",
        "contexto_fabrica": contexto,
        "arquitetura": {
            "neo4j": "GPS de navegação — relações, cadeias, rastreabilidade. NUNCA métricas.",
            "postgres": "Fonte da verdade — todos os números, KPIs e volumes.",
        },
        "fluxo_obrigatorio": [
            "0. iniciar_sessao_analise (esta tool)",
            "1. Neo4j → identificar OPs, recursos, produtos",
            "2. Postgres → buscar métricas reais",
            "3. analisar_performance_op / auditoria_detalhada_recurso",
            "4. executar_query_sql → apenas casos avançados, validar schema antes",
        ],
        "tabelas_postgres_validas": sorted(TABELAS_VALIDAS),
    }


# ==============================================================================
# TOOLS NEO4J — NAVEGAÇÃO / GÊMEO DIGITAL
# ==============================================================================

@mcp.tool()
def listar_esquema_grafo() -> dict:
    """
    Retorna Labels de nós e tipos de relacionamentos do Neo4j.

    Use para entender a topologia disponível antes de escrever Cypher.
    NÃO use os atributos retornados como métricas de produção.
    """
    try:
        labels = _neo4j_query("CALL db.labels() YIELD label RETURN collect(label) AS labels")[0]["labels"]
        rels = _neo4j_query("CALL db.relationshipTypes() YIELD relationshipType RETURN collect(relationshipType) AS rels")[0]["rels"]
        return {"Nós (Labels)": labels, "Relacionamentos": rels}
    except Exception as e:
        return {"erro": f"Falha ao ler esquema do Neo4j: {e}"}


@mcp.tool()
def executar_query_cypher(cypher_query: str) -> str:
    """
    Executa consultas Cypher no Neo4j (somente leitura).

    USE PARA: navegar relações, identificar cadeias de OP, rastrear origens,
    descobrir quais recursos/produtos investigar.

    NÃO USE PARA: obter métricas, pesos, quantidades ou KPIs.
    Os atributos dos nós (quantidade_real, peso_real, etc.) são metadados
    de contexto — os números reais estão no Postgres.

    Bloqueia: CREATE, DELETE, MERGE, SET, REMOVE, DROP.
    """
    proibidos = ["CREATE", "DELETE", "DETACH", "SET", "REMOVE", "MERGE", "DROP"]
    if any(kw in cypher_query.upper() for kw in proibidos):
        return "Bloqueado: apenas consultas de leitura são permitidas (MATCH, RETURN, WITH, OPTIONAL MATCH)."

    try:
        dados = _neo4j_query(cypher_query)
        if not dados:
            return "Nenhum resultado encontrado."
        return json.dumps(dados, indent=2, ensure_ascii=False, default=str)
    except Exception as e:
        return f"Erro Cypher: {e}"


@mcp.tool()
def buscar_ops_recurso(recurso_id: int, limite: int = 20) -> str:
    """
    Lista as últimas OPs executadas em um recurso com eficiência resumida.

    USE PARA: navegar o histórico de um recurso e selecionar OPs para
    análise detalhada. Os valores de eficiência aqui são aproximados
    (baseados em metadados do grafo). Para métricas precisas, use
    'analisar_performance_op' ou consulte o Postgres.

    Próximo passo recomendado: analisar_performance_op(op_id) para as
    OPs que apresentarem anomalias.
    """
    cypher = """
    MATCH (r:Recurso {id: $rid})<-[:EXECUTADA_EM]-(o:OrdemProducao)-[:PRODUZ]->(p:Produto)
    OPTIONAL MATCH (r)-[cap:CAPAZ_DE]->(p)
    WITH o, p, cap,
         duration.between(datetime(o.inicio_real), datetime(o.fim_real)).minutes AS mins
    WITH o, p, cap, mins,
         CASE
             WHEN mins > 0 AND cap.ritmo_padrao > 0
             THEN round(100.0 * (o.quantidade_real / toFloat(mins)) / cap.ritmo_padrao, 2)
             ELSE null
         END AS eficiencia_pct
    RETURN o.numero AS op,
           p.codigo  AS produto,
           o.situacao AS situacao,
           mins       AS duracao_min,
           eficiencia_pct
    ORDER BY o.inicio_real DESC
    LIMIT $lim
    """
    try:
        rows = _neo4j_query(cypher, {"rid": recurso_id, "lim": limite})
        if not rows:
            return f"Nenhuma OP encontrada para o recurso {recurso_id}."
        return json.dumps(rows, indent=2, ensure_ascii=False, default=str)
    except Exception as e:
        return f"Erro ao consultar grafo: {e}"


# ==============================================================================
# TOOLS POSTGRES — MÉTRICAS E FONTE DA VERDADE
# ==============================================================================

@mcp.tool()
def listar_esquema_banco() -> dict:
    """
    Retorna tabelas, colunas e tipos de dados do banco benchflex_dw.

    CHAME ANTES de escrever qualquer SQL manual para confirmar nomes
    de tabelas e colunas. Evita erros de 'tabela não existe'.
    """
    sql = """
    SELECT table_name, column_name, data_type
    FROM information_schema.columns
    WHERE table_schema = 'public'
    ORDER BY table_name, ordinal_position
    """
    try:
        df = _sql_query(sql)
        schema: dict[str, list[str]] = {}
        for _, row in df.iterrows():
            schema.setdefault(row["table_name"], []).append(
                f"{row['column_name']} ({row['data_type']})"
            )
        return schema
    except Exception as e:
        return {"erro": f"Falha ao ler esquema: {e}"}


@mcp.tool()
def executar_query_sql(sql_query: str) -> str:
    """
    Executa consultas SQL SELECT no Postgres (fonte da verdade).
    Limite automático de 100 linhas se não especificado.

    USE PARA: métricas, volumes, pesos, tempos e perdas não cobertos
    pelas tools especializadas (analisar_performance_op,
    auditoria_detalhada_recurso, consultar_inteligencia_fabrica).

    TABELAS VÁLIDAS: pcpapproducao, pcpapperda, pcpapparada, pcpapinsumo,
    pcp_op_recurso, pcp_op, pcp_cap_recurso, pcp_ficha, vw_dataset_ml.

    NUNCA USE: fato_perda, dim_recurso, fato_producao (não existem).

    Se incerto sobre nomes de colunas/tabelas, chame 'listar_esquema_banco' antes.
    Bloqueia: INSERT, UPDATE, DELETE, DROP, TRUNCATE, ALTER, CREATE, GRANT.
    """
    sql_upper = sql_query.upper().strip()

    proibidas = ["INSERT", "UPDATE", "DELETE", "DROP", "TRUNCATE", "ALTER", "CREATE", "GRANT"]
    for kw in proibidas:
        if kw in sql_upper:
            return f"Bloqueado: '{kw}' não é permitido. Use apenas SELECT."

    if "SELECT" not in sql_upper:
        return "Apenas queries SELECT são permitidas."

    # Valida tabelas referenciadas
    tabelas_invalidas = _validar_tabelas_sql(sql_query)
    if tabelas_invalidas:
        return (
            f"Erro de schema: as seguintes tabelas não existem no banco: {tabelas_invalidas}. "
            f"Tabelas válidas: {sorted(TABELAS_VALIDAS)}. "
            "Chame 'listar_esquema_banco' para confirmar o schema."
        )

    if "LIMIT" not in sql_upper:
        sql_query = sql_query.rstrip().rstrip(";") + " LIMIT 100"

    try:
        df = _sql_query(sql_query)
        if df.empty:
            return "Nenhum resultado encontrado."
        return df.to_markdown(index=False)
    except Exception as e:
        return f"Erro SQL: {e}"


# ==============================================================================
# TOOLS DE INTELIGÊNCIA — FactoryTools (híbrido Postgres + ML)
# ==============================================================================

@mcp.tool()
def consultar_inteligencia_fabrica() -> str:
    """
    Resumo executivo: Pareto de perdas, OEE real vs reportado e anomalias
    detectadas pelo motor de análise.

    USE COMO ponto de partida para qualquer investigação geral.
    Os números aqui vêm do Postgres via FactoryTools — são confiáveis.

    Próximos passos típicos:
    - Recurso com gap alto → auditoria_detalhada_recurso(recurso_id)
    - Produto com perda alta → investigar_causa_produto(produto_id)
    - OP anômala → analisar_performance_op(op_id)
    """
    try:
        data = tools_forense.get_overview()
        if "error" in data:
            return data["error"]
        return json.dumps(data, indent=2, ensure_ascii=False, default=str)
    except Exception as e:
        return f"Erro ao consultar inteligência: {e}"


@mcp.tool()
def auditoria_detalhada_recurso(recurso_id: int) -> dict:
    """
    Compara OEE reportado vs dados reais de balança (Postgres) para um recurso.
    Retorna gaps de disponibilidade, performance e qualidade com drill-down.

    USE QUANDO: o recurso aparecer com gap de OEE na inteligência da fábrica,
    ou quando suspeitar de sub/super-reporte de produção.

    Fonte dos números: Postgres (pcpapproducao + pcpapperda). Confiável.
    """
    try:
        return tools_forense.analyze_resource_gap(recurso_id)
    except Exception as e:
        return {"erro": str(e)}


@mcp.tool()
def investigar_causa_produto(produto_id: str) -> dict:
    """
    Pareto de causas de perda, custo de não-qualidade e recomendações
    para um produto específico.

    USE QUANDO: um produto aparecer com perda alta na inteligência da fábrica
    ou na auditoria de recurso.

    Fonte dos números: Postgres (pcpapperda + pcp_ficha). Confiável.

    Próximo passo recomendado: analisar_performance_op nas OPs com maior perda
    identificadas aqui.
    """
    try:
        return tools_forense.get_product_diagnose(produto_id)
    except Exception as e:
        return {"erro": str(e)}


@mcp.tool()
def analisar_performance_op(op_id: int) -> str:
    """
    Diagnóstico completo de uma OP: performance real, perdas e paradas.

    FONTE DE MÉTRICAS: Postgres (pcpapproducao, pcpapperda, pcpapparada).
    O Neo4j é usado apenas para contexto estrutural (produto, recurso, gabarito).

    USE QUANDO: uma OP aparecer como anômala na inteligência, na auditoria
    de recurso, ou ao investigar causa-raiz de perda.

    Retorna: ritmo real vs gabarito, eficiência %, peso produzido, peso perdido,
    paradas e motivos.
    """
    # 1. Contexto estrutural via Neo4j (navegação)
    cypher = """
    MATCH (o:OrdemProducao {numero: $op})
    OPTIONAL MATCH (o)-[:PRODUZ]->(p:Produto)
    OPTIONAL MATCH (o)-[:EXECUTADA_EM]->(r:Recurso)
    OPTIONAL MATCH (r)-[cap:CAPAZ_DE]->(p)
    RETURN
        o.numero          AS op,
        coalesce(p.codigo, 'N/A') AS produto,
        coalesce(r.id, -1)        AS recurso_id,
        coalesce(cap.ritmo_padrao, 0) AS ritmo_gabarito,
        o.inicio_real     AS inicio,
        o.fim_real        AS fim
    """
    try:
        nav = _neo4j_query(cypher, {"op": op_id})
        if not nav:
            return f"OP {op_id} não encontrada no Neo4j. Verifique se o sync foi executado."
        ctx = nav[0]
    except Exception as e:
        return f"Erro ao navegar no grafo: {e}"

    recurso_id = ctx["recurso_id"]

    # 2. Métricas reais via Postgres (fonte da verdade)
    try:
        df_prod = _sql_query(f"""
            SELECT
                SUM(peso)     AS peso_prod_kg,
                SUM(quantidade) AS qtd_prod,
                SUM(EXTRACT(EPOCH FROM (data_hora_fim - data_hora_ini)) / 60.0) AS minutos
            FROM pcpapproducao
            WHERE op = {op_id} AND recurso = {recurso_id}
        """)

        df_perda = _sql_query(f"""
            SELECT SUM(peso) AS peso_perda_kg
            FROM pcpapperda
            WHERE op = {op_id} AND recurso = {recurso_id}
        """)

        df_paradas = _sql_query(f"""
            SELECT
                descricao AS motivo,
                ROUND(EXTRACT(EPOCH FROM (data_hora_fim - data_hora_ini)) / 60.0, 1) AS minutos
            FROM pcpapparada
            WHERE op = {op_id} AND recurso = {recurso_id}
            ORDER BY minutos DESC
        """)
    except Exception as e:
        return f"Erro ao buscar métricas no Postgres: {e}"

    peso_prod  = float(df_prod["peso_prod_kg"].iloc[0] or 0)
    qtd_prod   = float(df_prod["qtd_prod"].iloc[0] or 0)
    minutos    = float(df_prod["minutos"].iloc[0] or 0)
    peso_perda = float(df_perda["peso_perda_kg"].iloc[0] or 0)

    ritmo_real     = round(qtd_prod / minutos, 4) if minutos > 0 else 0
    ritmo_gabarito = ctx["ritmo_gabarito"] or 0
    eficiencia     = round(100.0 * ritmo_real / ritmo_gabarito, 2) if ritmo_gabarito > 0 else "N/A"
    perc_perda     = round(100.0 * peso_perda / (peso_prod + peso_perda), 2) if (peso_prod + peso_perda) > 0 else 0

    paradas = df_paradas.to_dict(orient="records") if not df_paradas.empty else []

    report = {
        "op": op_id,
        "produto": ctx["produto"],
        "recurso_id": recurso_id,
        "performance": {
            "ritmo_real_un_min": ritmo_real,
            "ritmo_gabarito_un_min": ritmo_gabarito if ritmo_gabarito else "não cadastrado",
            "eficiencia_pct": eficiencia,
        },
        "producao": {
            "peso_produzido_kg": round(peso_prod, 2),
            "quantidade_produzida": round(qtd_prod, 2),
            "duracao_real_min": round(minutos, 1),
        },
        "qualidade": {
            "peso_perda_kg": round(peso_perda, 2),
            "perc_perda": perc_perda,
        },
        "paradas": paradas,
        "fonte_metricas": "Postgres (pcpapproducao + pcpapperda + pcpapparada)",
        "fonte_contexto": "Neo4j (produto, recurso, gabarito)",
    }

    return json.dumps(report, indent=2, ensure_ascii=False, default=str)


# ==============================================================================
# TOOLS ML — API EXTERNA
# ==============================================================================

@mcp.tool()
async def treinar_modelo_agora() -> str:
    """
    Solicita re-treinamento do modelo de ML via API interna.
    Pode demorar até 2 minutos.

    USE APÓS: ingestão de novos dados ou quando a acurácia do modelo
    cair abaixo do aceitável. Não use em análises rotineiras.
    """
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(f"{API_URL}/train", timeout=120.0)
            return f"Treinamento concluído: {resp.text}" if resp.status_code == 200 \
                else f"Erro API ({resp.status_code}): {resp.text}"
        except httpx.TimeoutException:
            return "Timeout: o treinamento pode ainda estar rodando. Verifique o status da API."
        except Exception as e:
            return f"Erro de conexão com API ML: {e}"


@mcp.tool()
async def simular_perda_processo(dados_processo: dict) -> str:
    """
    Predição de perda com base em parâmetros de processo via modelo ML.

    Exemplo de entrada: {"temperatura": 210, "velocidade": 45, "umidade": 62}
    Retorna: percentual de perda estimado e nível de confiança do modelo.

    USE PARA: simular cenários antes de ajustar parâmetros na linha,
    ou validar hipóteses levantadas na investigação forense.

    ATENÇÃO: resultado é uma predição do modelo, não um apontamento real.
    Para métricas reais, use sempre o Postgres.
    """
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{API_URL}/predict",
                json={"contexto": dados_processo},
                timeout=10.0,
            )
            return f"Predição: {resp.text}" if resp.status_code == 200 \
                else f"Erro API ({resp.status_code}): {resp.text}"
        except httpx.TimeoutException:
            return "Timeout: API de predição não respondeu em 10s."
        except Exception as e:
            return f"Erro de conexão com API ML: {e}"


# ==============================================================================
# ENTRY POINT
# ==============================================================================

if __name__ == "__main__":
    mcp.run()