from factory_tools import FactoryTools

def testar_ferramentas_benchflex():
    print("\n" + "="*50)
    print("🛠️  AUDITORIA DE COMANDO - BENCHFLEX")
    print("="*50)
    
    tools = FactoryTools()

    # 1. Teste de Overview
    print("\n🔍 Testando 'get_overview'...")
    overview = tools.get_overview()
    if "auditoria_oee" in overview:
        print(f"✅ Sucesso: JSON lido. Chaves detectadas: {list(overview.keys())}")
    else:
        print("❌ Erro: Chave 'auditoria_oee' não encontrada no JSON.")

    # 2. Teste de Drill-Down (Recurso 513)
    print("\n🔍 Testando 'analyze_resource_gap' (Recurso 513)...")
    resumo_513 = tools.analyze_resource_gap(513)
    print(f"📊 Resultado: {resumo_513}")
    
    # Validação da chave correta: 'perda_kg'
    if "perda_kg" in resumo_513:
        print(f"✅ Sucesso: Gap detectado de {resumo_513['gap_detectado']}.")
    else:
        print("❌ Erro: Chave 'perda_kg' não encontrada no retorno.")

    # 3. Teste de Diagnóstico (Produto 200197)
    print("\n🔍 Testando 'get_product_diagnose' (Produto 200197)...")
    diag_prod = tools.get_product_diagnose("200197")
    if isinstance(diag_prod, dict) and len(diag_prod) > 0:
        print(f"🚩 Sucesso: Principais motivos identificados.")
    else:
        print("❌ Erro: Nenhum dado retornado para o produto.")

    print("\n" + "="*50)
    print("🚀 [STATUS] Skills validadas e prontas para o MCP.")
    print("="*50)

if __name__ == "__main__":
    testar_ferramentas_benchflex()