from database import load_all_factory_data

def test_extraction():
    print("🚀 Iniciando extração bruta BenchFlex...")
    data_dict = load_all_factory_data()
    
    total_geral = 0
    print("\n--- Auditoria de Chão de Fábrica ---")
    for tabela, df in data_dict.items():
        count = len(df)
        total_geral += count
        print(f"📦 Tabela: {tabela:15} | Registros: {count}")
    
    print("-" * 36)
    print(f"📊 TOTAL ACUMULADO: {total_geral} registros.")
    
    if total_geral >= 75000:
        print("\n✅ VALIDAÇÃO 150%: Massa de dados íntegra. Sem funil de SQL.")
    else:
        print(f"\n⚠️ ALERTA: Ainda faltam dados. Esperado: ~75k | Obtido: {total_geral}")

if __name__ == "__main__":
    test_extraction()