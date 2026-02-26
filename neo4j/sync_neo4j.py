import pandas as pd
from sqlalchemy import create_engine
from neo4j import GraphDatabase
import hashlib

# ==============================================================================
# CONFIGURAÇÕES
# ==============================================================================
PG_URL = "postgresql://taskmaster:taskmaster@localhost:5433/benchflex_dw"
NEO_URL = "bolt://localhost:7687"
NEO_AUTH = ("neo4j", "senha_mestra_123")

pg_engine  = create_engine(PG_URL)
neo_driver = GraphDatabase.driver(NEO_URL, auth=NEO_AUTH)

# ==============================================================================
# MAPEAMENTO DE ETAPAS
# Etapa é o tipo de operação que ocorre naquele recurso
# Prefixo do produto indica o nível na cadeia produtiva:
#   1xxxxx = produto final (acabado)
#   2xxxxx = semiacabado
#   3xxxxx = intermediário nível 2
#   4xxxxx = intermediário nível 3 (matéria-prima transformada)
# ==============================================================================
ETAPA_NOME = {
    10: "EXTRUSÃO",
    20: "IMPRESSÃO",
    40: "CORTE",
    41: "CORTE_ESPECIAL",
    50: "ACABAMENTO",
    51: "ACABAMENTO_ESPECIAL",
    53: "ACABAMENTO_3",
    54: "ACABAMENTO_4",
    55: "ACABAMENTO_5",
}

PREFIXO_NIVEL = {
    "1": "PRODUTO_FINAL",
    "2": "SEMIACABADO",
    "3": "INTERMEDIARIO_2",
    "4": "INTERMEDIARIO_3",
}

# ==============================================================================
# CATEGORIZAÇÃO DE MOTIVOS DE PARADA
# ==============================================================================
CATEGORIA_PARADA = {
    # SETUP
    "SETUP": "SETUP",
    "AQUECIMENTO": "SETUP",
    "TROCA DE BOBINA": "SETUP",
    "TROCA DE CAMISA E ENGRENAGEM": "SETUP",
    "COLAGEM DE CLICHÊ": "SETUP",
    "AJUSTE DE CLICHE": "SETUP",
    "TROCA DA FACA": "SETUP",
    "TROCA DE TELA": "SETUP",
    "TROCA DE MATRIZ": "SETUP",
    "TROCA DA BORRACHA DE VEDAÇÃO": "SETUP",
    # PROCESSO
    "AJUSTE DE PROCESSO": "PROCESSO",
    "EMBALAGEM INTERNA": "PROCESSO",
    "ORGANIZAÇÃO": "PROCESSO",
    "SEPARAÇÃO DE MATERIAL": "PROCESSO",
    "PESAGEM": "PROCESSO",
    "FORMULAÇÃO  DE TINTAS": "PROCESSO",
    "FORMULAÇÃO DE TINTAS": "PROCESSO",
    # QUALIDADE
    "LIMPEZA": "QUALIDADE",
    "LIMPEZA DAS BOMBAS": "QUALIDADE",
    "LIMPEZA DO TAMBOR CENTRAL": "QUALIDADE",
    "LIMPEZA DOS FILTROS": "QUALIDADE",
    "LIMPEZA DA CALANDRA": "QUALIDADE",
    "LIMPEZA DO CLICHE": "QUALIDADE",
    # MANUTENÇÃO
    "MANUTENCAO CORRETIVA": "MANUTENÇÃO",
    "MANUTENCAO PREVENTIVA": "MANUTENÇÃO",
    "MANUTENCAO PREVENTINA": "MANUTENÇÃO",   # typo nos dados
    "FALTA DE AGUA/LUZ/AR": "MANUTENÇÃO",
    # GESTÃO
    "SEM COLABORADOR": "GESTÃO",
    "ESCALA DE HORARIO": "GESTÃO",
    "INTERVALO": "GESTÃO",
    "REUNIAO": "GESTÃO",
    "FERIAS COLETIVAS": "GESTÃO",
    # PLANEJAMENTO
    "FALTA DE PRODUCAO": "PLANEJAMENTO",
    "FALTA DE BOBINA": "PLANEJAMENTO",
}

def extrair_motivo_limpo(descricao: str) -> tuple:
    """'7-AJUSTE DE PROCESSO' -> ('AJUSTE DE PROCESSO', 'PROCESSO')"""
    if not descricao:
        return "NÃO INFORMADO", "SEM CATEGORIA"
    partes = str(descricao).strip().split("-", 1)
    motivo = partes[-1].strip().upper()
    categoria = CATEGORIA_PARADA.get(motivo, "OUTROS")
    return motivo, categoria

def nivel_produto(codigo: str) -> str:
    prefixo = str(codigo)[:1]
    return PREFIXO_NIVEL.get(prefixo, "DESCONHECIDO")


# ==============================================================================
# SYNC PRINCIPAL
# ==============================================================================
def sync_benchflex():
    print("🗑️  Limpando grafo anterior...")
    with neo_driver.session() as session:
        session.run("MATCH (n) DETACH DELETE n")
    print("✅ Grafo limpo.\n")

    # --------------------------------------------------------------------------
    # CARGA POSTGRESQL
    # --------------------------------------------------------------------------
    print("📥 Carregando dados do PostgreSQL...")

    # Hierarquia completa de OPs com nível calculado recursivamente
    df_hierarquia = pd.read_sql("""
        WITH RECURSIVE hier AS (
            SELECT op, op_principal, produto, situacao, quantidade, peso,
                   data_entrega, versao, composicao, descricao_situacao,
                   1 AS nivel,
                   op AS raiz
            FROM pcp_op
            WHERE op_principal = 0 OR op_principal IS NULL

            UNION ALL

            SELECT o.op, o.op_principal, o.produto, o.situacao, o.quantidade,
                   o.peso, o.data_entrega, o.versao, o.composicao,
                   o.descricao_situacao,
                   h.nivel + 1,
                   h.raiz
            FROM pcp_op o
            JOIN hier h ON o.op_principal = h.op
            WHERE o.op_principal != 0
        )
        SELECT * FROM hier
    """, pg_engine)

    # Fila de produção: etapas planejadas por OP (sequência de recursos)
    df_fila = pd.read_sql("""
        SELECT op, recurso, etapa, produto, versao,
               data_prog_ini, data_prog_fim,
               op_principal
        FROM pcp_op_recurso
        ORDER BY op, etapa
    """, pg_engine)

    # Apontamentos reais
    df_producao = pd.read_sql("""
        SELECT op, recurso, produto, data_hora_ini, data_hora_fim, quantidade, peso
        FROM pcpapproducao
        WHERE op IS NOT NULL AND recurso IS NOT NULL AND produto IS NOT NULL
    """, pg_engine)

    df_perdas = pd.read_sql("""
        SELECT op, recurso, produto, data_hora, peso
        FROM pcpapperda
        WHERE op IS NOT NULL AND recurso IS NOT NULL
    """, pg_engine)

    df_paradas = pd.read_sql("""
        SELECT op, recurso, data_hora_ini, data_hora_fim, descricao
        FROM pcpapparada
        WHERE op IS NOT NULL AND recurso IS NOT NULL
    """, pg_engine)

    df_insumo = pd.read_sql("""
        SELECT sequencial, op, recurso, insumo, quantidade, peso, lote, data_hora
        FROM pcpapinsumo
        WHERE op IS NOT NULL AND insumo IS NOT NULL
    """, pg_engine)

    # Capacidade/gabarito
    df_cap = pd.read_sql("""
        SELECT recurso, codigo AS produto, unidade, etapa,
               minutos_unidade, perc_eficiencia, tempo_acerto
        FROM pcp_cap_recurso
        WHERE minutos_unidade > 0
    """, pg_engine)

    # Ficha técnica (atributos relevantes)
    ATRIBUTOS = [
        'ESPESSURA', 'LARGURA', 'GRAMATURA', 'DENSIDADE', 'PESO_BOBINA',
        'ESPESSURA_FINAL', 'LARGURA_FINAL', 'ALTURA_FINAL', 'TIPO_IMPRESSAO',
        'SISTEMA_EXTRUSAO', 'TUBETE', 'QUANTIDADE_POR_PACOTE'
    ]
    df_ficha = pd.read_sql("""
        SELECT produto, nome, valor_padrao FROM pcp_ficha
        WHERE valor_padrao IS NOT NULL AND valor_padrao != ''
          AND nome IN ({})
    """.format(','.join([f"'{a}'" for a in ATRIBUTOS])), pg_engine)

    print(f"   OPs: {len(df_hierarquia):,} | Fila: {len(df_fila):,} | "
          f"Produção: {len(df_producao):,} | Perdas: {len(df_perdas):,} | "
          f"Paradas: {len(df_paradas):,} | Insumos: {len(df_insumo):,}\n")

    # --------------------------------------------------------------------------
    # PRÉ-PROCESSAMENTOS
    # --------------------------------------------------------------------------

    df_hierarquia['nivel_produto'] = df_hierarquia['produto'].astype(str).apply(nivel_produto)

    df_fila['etapa_nome'] = df_fila['etapa'].map(ETAPA_NOME).fillna(
        "ETAPA_" + df_fila['etapa'].astype(str)
    )

    df_paradas[['motivo', 'categoria']] = df_paradas['descricao'].apply(
        lambda d: pd.Series(extrair_motivo_limpo(str(d)))
    )

    ficha_pivot = (
        df_ficha
        .pivot_table(index='produto', columns='nome', values='valor_padrao', aggfunc='last')
        .reset_index()
        .fillna("")
    )

    # --------------------------------------------------------------------------
    # ESCRITA NO NEO4J
    # --------------------------------------------------------------------------
    print("🚀 Iniciando sincronização no Neo4j...\n")

    with neo_driver.session() as session:

        # --- ÍNDICES ----------------------------------------------------------
        print("📌 Criando índices...")
        for idx in [
            "CREATE INDEX IF NOT EXISTS FOR (o:OrdemProducao) ON (o.numero)",
            "CREATE INDEX IF NOT EXISTS FOR (r:Recurso) ON (r.id)",
            "CREATE INDEX IF NOT EXISTS FOR (p:Produto) ON (p.codigo)",
            "CREATE INDEX IF NOT EXISTS FOR (pa:Parada) ON (pa.id)",
            "CREATE INDEX IF NOT EXISTS FOR (pe:Perda) ON (pe.id)",
            "CREATE INDEX IF NOT EXISTS FOR (m:MotivoParada) ON (m.nome)",
            "CREATE INDEX IF NOT EXISTS FOR (i:Insumo) ON (i.codigo)",
            "CREATE INDEX IF NOT EXISTS FOR (e:Etapa) ON (e.codigo)",
        ]:
            session.run(idx)

        # --- RECURSOS ---------------------------------------------------------
        print("⚙️  Criando nós Recurso...")
        recursos_cap = df_cap[['recurso', 'etapa', 'unidade']].drop_duplicates('recurso')
        recursos_ap  = pd.DataFrame({'recurso': list(
            set(df_producao['recurso'].unique()) |
            set(df_perdas['recurso'].unique())   |
            set(df_paradas['recurso'].unique())
        )})
        todos_recursos = pd.merge(recursos_ap, recursos_cap, on='recurso', how='left').fillna("")
        session.run("""
            UNWIND $batch AS row
            MERGE (r:Recurso {id: toInteger(row.recurso)})
            SET r.etapa_padrao = row.etapa,
                r.unidade      = row.unidade
        """, batch=todos_recursos.to_dict('records'))

        # --- ETAPAS -----------------------------------------------------------
        print("🔧 Criando nós Etapa e vinculando Recursos...")
        session.run("""
            UNWIND $batch AS row
            MERGE (e:Etapa {codigo: row.codigo})
            SET e.nome = row.nome
        """, batch=[{"codigo": k, "nome": v} for k, v in ETAPA_NOME.items()])

        fila_etapa = df_fila[['recurso', 'etapa']].drop_duplicates()
        session.run("""
            UNWIND $batch AS row
            MATCH (r:Recurso {id: toInteger(row.recurso)})
            MATCH (e:Etapa {codigo: toInteger(row.etapa)})
            MERGE (r)-[:REALIZA]->(e)
        """, batch=fila_etapa.to_dict('records'))

        # --- MOTIVOS DE PARADA ------------------------------------------------
        print("🔴 Criando nós MotivoParada...")
        motivos = df_paradas[['motivo', 'categoria']].drop_duplicates()
        session.run("""
            UNWIND $batch AS row
            MERGE (m:MotivoParada {nome: row.motivo})
            SET m.categoria = row.categoria
        """, batch=motivos.to_dict('records'))

        # --- PRODUTOS + FICHA TÉCNICA -----------------------------------------
        print("📦 Criando nós Produto...")
        produtos_ids = (
            set(df_hierarquia['produto'].astype(str).unique()) |
            set(df_producao['produto'].astype(str).unique())
        )
        session.run("""
            UNWIND $batch AS row
            MERGE (p:Produto {codigo: row.codigo})
            SET p.nivel = row.nivel
        """, batch=[{"codigo": c, "nivel": nivel_produto(c)} for c in produtos_ids])

        if len(ficha_pivot) > 0:
            session.run("""
                UNWIND $batch AS row
                MATCH (p:Produto {codigo: toString(row.produto)})
                SET p += row
            """, batch=ficha_pivot.to_dict('records'))

        # --- INSUMOS ----------------------------------------------------------
        print("🧪 Criando nós Insumo...")
        session.run("""
            UNWIND $batch AS row
            MERGE (i:Insumo {codigo: row.codigo})
        """, batch=[{"codigo": str(i)} for i in df_insumo['insumo'].dropna().unique()])

        # --- ORDENS DE PRODUÇÃO -----------------------------------------------
        print("📋 Criando nós OrdemProducao com nível hierárquico...")
        op_batch = df_hierarquia.fillna("").to_dict('records')
        session.run("""
            UNWIND $batch AS row
            MERGE (o:OrdemProducao {numero: toInteger(row.op)})
            SET o.produto_codigo   = toString(row.produto),
                o.nivel_hierarquia = toInteger(row.nivel),
                o.nivel_produto    = toString(row.nivel_produto),
                o.raiz_op          = toInteger(row.raiz),
                o.situacao         = toString(row.situacao),
                o.desc_situacao    = toString(row.descricao_situacao),
                o.quantidade_plan  = toFloat(row.quantidade),
                o.peso_plan        = toFloat(row.peso),
                o.data_entrega     = toString(row.data_entrega),
                o.versao           = toString(row.versao),
                o.composicao       = toString(row.composicao)
        """, batch=op_batch)

        # OP -[PRODUZ]-> Produto
        session.run("""
            UNWIND $batch AS row
            MATCH (o:OrdemProducao {numero: toInteger(row.op)})
            MATCH (p:Produto {codigo: toString(row.produto)})
            MERGE (o)-[:PRODUZ]->(p)
        """, batch=op_batch)

        # --- HIERARQUIA MULTINÍVEL: OP_FILHA -[ALIMENTA]-> OP_PAI ------------
        # Percorre todos os níveis (4→3, 3→2, 2→1) em uma única passagem
        print("🔗 Construindo hierarquia multinível (ALIMENTA)...")
        cadeia = df_hierarquia[
            (df_hierarquia['op_principal'].notna()) &
            (df_hierarquia['op_principal'] != 0) &
            (df_hierarquia['op_principal'] != df_hierarquia['op'])
        ][['op', 'op_principal', 'nivel']].copy()

        session.run("""
            UNWIND $batch AS row
            MATCH (filha:OrdemProducao {numero: toInteger(row.op)})
            MATCH (pai:OrdemProducao {numero: toInteger(row.op_principal)})
            MERGE (filha)-[a:ALIMENTA]->(pai)
            SET a.nivel_origem = toInteger(row.nivel)
        """, batch=cadeia.to_dict('records'))

        # --- FILA DE PRODUÇÃO: OP -[NA_FILA_DE]-> Recurso --------------------
        # Planejamento: quais recursos a OP vai usar e em qual etapa
        print("📅 Vinculando OPs à fila de produção (NA_FILA_DE + REQUER_ETAPA)...")
        fila_batch = df_fila.fillna("").to_dict('records')
        session.run("""
            UNWIND $batch AS row
            MATCH (o:OrdemProducao {numero: toInteger(row.op)})
            MATCH (r:Recurso {id: toInteger(row.recurso)})
            MATCH (e:Etapa {codigo: toInteger(row.etapa)})
            MERGE (o)-[f:NA_FILA_DE]->(r)
            SET f.etapa         = toInteger(row.etapa),
                f.etapa_nome    = row.etapa_nome,
                f.data_prog_ini = toString(row.data_prog_ini),
                f.data_prog_fim = toString(row.data_prog_fim)
            MERGE (o)-[:REQUER_ETAPA]->(e)
        """, batch=fila_batch)

        # --- EXECUÇÃO REAL ----------------------------------------------------
        print("🏭 Vinculando execução real (EXECUTADA_EM)...")
        exec_batch = df_producao.fillna("").to_dict('records')
        session.run("""
            UNWIND $batch AS row
            MATCH (o:OrdemProducao {numero: toInteger(row.op)})
            MATCH (r:Recurso {id: toInteger(row.recurso)})
            MERGE (o)-[ex:EXECUTADA_EM]->(r)
            SET ex.inicio_real     = toString(row.data_hora_ini),
                ex.fim_real        = toString(row.data_hora_fim),
                ex.quantidade_real = toFloat(row.quantidade),
                ex.peso_real       = toFloat(row.peso),
                o.inicio_real      = toString(row.data_hora_ini),
                o.fim_real         = toString(row.data_hora_fim),
                o.quantidade_real  = toFloat(row.quantidade),
                o.peso_real        = toFloat(row.peso)
        """, batch=exec_batch)

        # --- GABARITO ---------------------------------------------------------
        print("⏱️  Injetando Gabaritos de Engenharia (CAPAZ_DE)...")
        session.run("""
            UNWIND $batch AS row
            MATCH (r:Recurso {id: toInteger(row.recurso)})
            MATCH (p:Produto {codigo: toString(row.produto)})
            MERGE (r)-[c:CAPAZ_DE]->(p)
            SET c.ritmo_padrao    = toFloat(row.minutos_unidade),
                c.perc_eficiencia = toFloat(row.perc_eficiencia),
                c.tempo_acerto    = toInteger(row.tempo_acerto),
                c.etapa           = toInteger(row.etapa),
                c.unidade         = toString(row.unidade)
        """, batch=df_cap.fillna(0).to_dict('records'))

        # --- PERDAS -----------------------------------------------------------
        print("📉 Sincronizando Perdas...")
        perdas_batch = []
        for _, row in df_perdas.iterrows():
            hid = hashlib.md5(
                f"{row['op']}{row['recurso']}{row['data_hora']}{row['peso']}".encode()
            ).hexdigest()
            perdas_batch.append({
                "id": hid,
                "op": int(row['op']),
                "recurso": int(row['recurso']),
                "produto": str(row['produto']) if row['produto'] else "",
                "timestamp": str(row['data_hora']),
                "peso": float(row['peso']) if row['peso'] else 0.0,
            })
        session.run("""
            UNWIND $batch AS row
            MATCH (o:OrdemProducao {numero: row.op})
            MATCH (r:Recurso {id: row.recurso})
            MERGE (pe:Perda {id: row.id})
            SET pe.timestamp = row.timestamp,
                pe.peso      = row.peso,
                pe.produto   = row.produto
            MERGE (o)-[:GEROU_PERDA]->(pe)
            MERGE (pe)-[:OCORREU_EM]->(r)
        """, batch=perdas_batch)

        # --- PARADAS ----------------------------------------------------------
        print("🛑 Sincronizando Paradas...")
        paradas_batch = []
        for _, row in df_paradas.iterrows():
            hid = hashlib.md5(
                f"{row['op']}{row['recurso']}{row['data_hora_ini']}{row['descricao']}".encode()
            ).hexdigest()
            paradas_batch.append({
                "id": hid,
                "op": int(row['op']),
                "recurso": int(row['recurso']),
                "inicio": str(row['data_hora_ini']),
                "fim": str(row['data_hora_fim']) if row['data_hora_fim'] else "",
                "motivo": row['motivo'],
                "categoria": row['categoria'],
            })
        session.run("""
            UNWIND $batch AS row
            MATCH (o:OrdemProducao {numero: row.op})
            MATCH (r:Recurso {id: row.recurso})
            MATCH (m:MotivoParada {nome: row.motivo})
            MERGE (pa:Parada {id: row.id})
            SET pa.inicio    = row.inicio,
                pa.fim       = row.fim,
                pa.motivo    = row.motivo,
                pa.categoria = row.categoria
            MERGE (o)-[:TEVE_PARADA]->(pa)
            MERGE (pa)-[:OCORREU_EM]->(r)
            MERGE (pa)-[:CLASSIFICADA_COMO]->(m)
        """, batch=paradas_batch)

        # --- INSUMOS ----------------------------------------------------------
        print("🔄 Registrando consumo de Insumos nas OPs...")
        session.run("""
            UNWIND $batch AS row
            MATCH (o:OrdemProducao {numero: toInteger(row.op)})
            MATCH (i:Insumo {codigo: toString(row.insumo)})
            CREATE (o)-[c:CONSUMIU]->(i)
            SET c.sequencial = toInteger(row.sequencial),
                c.quantidade = toFloat(row.quantidade),
                c.peso       = toFloat(row.peso),
                c.lote       = toString(row.lote),
                c.data_hora  = toString(row.data_hora),
                c.recurso_id = toInteger(row.recurso)
        """, batch=df_insumo.fillna("").to_dict('records'))

        # --- RESUMO FINAL -----------------------------------------------------
        print("\n📊 Grafo construído:")
        result = session.run("""
            MATCH (n) RETURN labels(n)[0] AS label, COUNT(n) AS total
            ORDER BY total DESC
        """)
        print("\n   NÓS:")
        for r in result:
            print(f"   {r['label']:25s} → {r['total']:>8,}")

        result = session.run("""
            MATCH ()-[r]->() RETURN type(r) AS rel, COUNT(r) AS total
            ORDER BY total DESC
        """)
        print("\n   RELACIONAMENTOS:")
        for r in result:
            print(f"   {r['rel']:25s} → {r['total']:>8,}")

    print("\n🏁 Grafo multinível construído com sucesso!")
    print("""
   MODELO DE NAVEGAÇÃO (GPS da Fábrica):

   [Insumo] ←CONSUMIU── [OP nível 4] ──ALIMENTA→ [OP nível 3]
                               │                        │
                         NA_FILA_DE               ALIMENTA
                               ↓                        ↓
                          [Recurso]              [OP nível 2]
                         REALIZA↓                    │
                           [Etapa]             ALIMENTA
                                                     ↓
   [Perda] ←GEROU_PERDA── [OP raiz] ──PRODUZ→ [Produto]
   [Parada]←TEVE_PARADA──     │
       └──CLASSIFICADA_COMO→ [MotivoParada]
    """)


if __name__ == "__main__":
    sync_benchflex()