import json

def auditoria_final():
    with open("factory_insights.json", "r", encoding='utf-8') as f:
        data = json.load(f)

    print("\n" + "="*60)
    print("🔬 PRISMA DE DADOS - BENCHFLEX (FORENSE)")
    print("="*60)

    # 1. CONTRASTE OEE
    print("\n🔍 CONTRASTE DE OEE (REPORTADO VS REALIDADE):")
    for r in data.get("auditoria_oee", []):
        if r['oee_reportado'] > 0:
            print(f"Recurso: {r['recurso']:4} | OEE Rep: {r['oee_reportado']:6.2f}% | Qualidade Real: {r['qualidade_real']:6.2f}% | GAP: {r['gap_oee']:6.2f}%")

    # 2. CAUSAS DE PERDA
    print("\n🚩 TOP 5 CAUSAS RAIZ DE PERDA:")
    for c in data.get("causas_perda", [])[:5]:
        print(f"- {c['fator']:35} | Influência: {c['peso']*100:.2f}%")

    # 3. ANOMALIAS
    print(f"\n⚠️ ANOMALIAS DETECTADAS: {len(data.get('anomalias', []))} casos críticos encontrados.")

    print("\n" + "="*60)

if __name__ == "__main__":
    auditoria_final()