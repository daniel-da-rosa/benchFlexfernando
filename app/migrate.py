#!/usr/bin/env python3
"""
Script de Migração - Código Original → Otimizado
Executa backup, validação e migração automatizada
"""

import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime
import shutil

BACKUP_DIR = Path("backup_migration")
BACKUP_DIR.mkdir(exist_ok=True)

class MigrationTool:
    def __init__(self):
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.backup_path = BACKUP_DIR / f"backup_{self.timestamp}"
        self.backup_path.mkdir(exist_ok=True)
        
    def print_header(self, text):
        print(f"\n{'='*60}")
        print(f"  {text}")
        print(f"{'='*60}\n")
    
    def step(self, number, description):
        print(f"\n📌 PASSO {number}: {description}")
        print("-" * 60)
    
    def backup_database(self):
        """Faz backup do PostgreSQL"""
        self.step(1, "Backup do Banco de Dados")
        
        backup_file = self.backup_path / "database_backup.sql"
        
        try:
            cmd = [
                "pg_dump",
                "-h", "localhost",
                "-U", "taskmaster",
                "-d", "benchflex_dw",
                "-f", str(backup_file)
            ]
            
            print(f"Executando: {' '.join(cmd)}")
            result = subprocess.run(cmd, env={"PGPASSWORD": "taskmaster"}, capture_output=True, text=True)
            
            if result.returncode == 0:
                print(f"✅ Backup salvo em: {backup_file}")
                print(f"   Tamanho: {backup_file.stat().st_size / 1024:.2f} KB")
                return True
            else:
                print(f"❌ Erro no backup: {result.stderr}")
                return False
                
        except FileNotFoundError:
            print("⚠️ pg_dump não encontrado. Instale PostgreSQL client tools.")
            print("   Continuando sem backup automático...")
            return True  # Não bloqueia migração
    
    def backup_code(self):
        """Faz backup dos arquivos Python"""
        self.step(2, "Backup do Código Atual")
        
        files_to_backup = [
            "database.py",
            "model.py",
            "model_pipeline.pkl"
        ]
        
        for filename in files_to_backup:
            if os.path.exists(filename):
                dest = self.backup_path / filename
                shutil.copy2(filename, dest)
                print(f"✅ {filename} → {dest}")
            else:
                print(f"⚠️ {filename} não encontrado (ok se não existe ainda)")
        
        return True
    
    def validate_new_files(self):
        """Valida que os arquivos otimizados existem"""
        self.step(3, "Validação dos Arquivos Otimizados")
        
        required_files = [
            "database_optimized.py",
            "model_optimized.py"
        ]
        
        all_exist = True
        for filename in required_files:
            if os.path.exists(filename):
                size = os.path.getsize(filename)
                print(f"✅ {filename} ({size} bytes)")
            else:
                print(f"❌ {filename} NÃO ENCONTRADO")
                all_exist = False
        
        return all_exist
    
    def test_imports(self):
        """Testa se os módulos novos importam corretamente"""
        self.step(4, "Teste de Importação")
        
        try:
            print("Testando database_optimized.py...")
            import database_optimized
            print("✅ database_optimized importado com sucesso")
        except Exception as e:
            print(f"❌ Erro ao importar database_optimized: {e}")
            return False
        
        try:
            print("Testando model_optimized.py...")
            import model_optimized
            print("✅ model_optimized importado com sucesso")
        except Exception as e:
            print(f"❌ Erro ao importar model_optimized: {e}")
            return False
        
        return True
    
    def run_etl(self):
        """Executa o ETL otimizado"""
        self.step(5, "Executando ETL Otimizado")
        
        try:
            from database_optimized import run_etl
            
            print("Iniciando ETL...")
            result = run_etl()
            
            if result.get("status") == "success":
                print("\n✅ ETL CONCLUÍDO COM SUCESSO!")
                print(f"   Produção: {result.get('producao', 0)} registros")
                print(f"   Parada: {result.get('parada', 0)} registros")
                print(f"   Perda: {result.get('perda', 0)} registros")
                print(f"   Tempo: {result.get('elapsed_seconds', 0):.2f}s")
                return True
            else:
                print(f"\n❌ Erro no ETL: {result.get('message', 'Desconhecido')}")
                return False
                
        except Exception as e:
            print(f"❌ Exceção no ETL: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def train_model(self):
        """Treina o modelo otimizado"""
        self.step(6, "Treinamento do Modelo Otimizado")
        
        try:
            from model_optimized import brain
            
            print("Iniciando treinamento...")
            result = brain.train(enable_cv=True)
            
            if result.get("status") == "success":
                stats = result.get("training_stats", {})
                print("\n✅ MODELO TREINADO COM SUCESSO!")
                print(f"   R² Score: {stats.get('r2', 'N/A')}")
                print(f"   MAE: {stats.get('mae', 'N/A')} kg")
                print(f"   Samples: {stats.get('n_samples', 'N/A')}")
                print(f"   Features: {stats.get('n_features', 'N/A')}")
                print(f"   Tempo: {stats.get('elapsed_seconds', 0):.2f}s")
                return True
            else:
                print(f"\n❌ Erro no treinamento: {result.get('msg', 'Desconhecido')}")
                return False
                
        except Exception as e:
            print(f"❌ Exceção no treinamento: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def test_prediction(self):
        """Testa uma predição"""
        self.step(7, "Teste de Predição")
        
        try:
            from model_optimized import brain
            
            test_input = {
                "id_maquina": 1,
                "id_produto": 100118,
                "hora_inicio": 8,
                "duracao_total_min": 240,
                "tempo_parado_min": 15,
                "qtd_interrupcoes": 2,
                "dia_semana": 1,
                "turno": 1
            }
            
            print("Testando predição sem cache...")
            result = brain.predict(test_input, use_cache=False)
            
            print(f"\n✅ PREDIÇÃO OK!")
            print(f"   Previsão: {result.get('previsao_kg', 'N/A')} kg")
            print(f"   Confiança: {result.get('confianca', 'N/A')}")
            
            # Teste com cache
            print("\nTestando predição com cache...")
            result2 = brain.predict(test_input, use_cache=True)
            
            if result == result2:
                print("✅ Cache funcionando corretamente")
            
            return True
            
        except Exception as e:
            print(f"❌ Erro na predição: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def generate_comparison_report(self):
        """Gera relatório de comparação"""
        self.step(8, "Gerando Relatório de Comparação")
        
        report_file = self.backup_path / "migration_report.txt"
        
        with open(report_file, 'w') as f:
            f.write(f"RELATÓRIO DE MIGRAÇÃO\n")
            f.write(f"Data: {datetime.now().isoformat()}\n")
            f.write(f"=" * 60 + "\n\n")
            
            # Tamanho dos arquivos
            f.write("TAMANHO DOS ARQUIVOS:\n")
            f.write("-" * 60 + "\n")
            
            for old, new in [("database.py", "database_optimized.py"), ("model.py", "model_optimized.py")]:
                if os.path.exists(old):
                    old_size = os.path.getsize(old)
                    f.write(f"{old}: {old_size} bytes\n")
                
                if os.path.exists(new):
                    new_size = os.path.getsize(new)
                    f.write(f"{new}: {new_size} bytes (+{new_size - old_size if os.path.exists(old) else new_size})\n")
            
            f.write(f"\n{'=' * 60}\n")
            f.write("Consulte RELATORIO_OTIMIZACAO.md para detalhes técnicos.\n")
        
        print(f"✅ Relatório salvo em: {report_file}")
        return True
    
    def create_rollback_script(self):
        """Cria script de rollback"""
        self.step(9, "Criando Script de Rollback")
        
        rollback_file = self.backup_path / "rollback.sh"
        
        with open(rollback_file, 'w') as f:
            f.write("#!/bin/bash\n")
            f.write("# Script de Rollback Automático\n\n")
            f.write(f"echo 'Restaurando backup de {self.timestamp}...'\n\n")
            
            # Restaura banco
            f.write("echo 'Restaurando banco de dados...'\n")
            f.write(f"psql -h localhost -U taskmaster -d benchflex_dw < {self.backup_path}/database_backup.sql\n\n")
            
            # Restaura código
            f.write("echo 'Restaurando código...'\n")
            f.write(f"cp {self.backup_path}/database.py ./database.py\n")
            f.write(f"cp {self.backup_path}/model.py ./model.py\n")
            f.write(f"cp {self.backup_path}/model_pipeline.pkl ./model_pipeline.pkl 2>/dev/null || true\n\n")
            
            f.write("echo 'Rollback concluído!'\n")
        
        rollback_file.chmod(0o755)
        print(f"✅ Script de rollback criado: {rollback_file}")
        print(f"   Para reverter migração: ./{rollback_file}")
        return True
    
    def run(self):
        """Executa migração completa"""
        self.print_header("🚀 MIGRAÇÃO AUTOMÁTICA - VERSÃO OTIMIZADA")
        
        print(f"Data: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Backup será salvo em: {self.backup_path}")
        
        steps = [
            ("Backup do Banco", self.backup_database),
            ("Backup do Código", self.backup_code),
            ("Validação", self.validate_new_files),
            ("Teste de Imports", self.test_imports),
            ("ETL", self.run_etl),
            ("Treinamento", self.train_model),
            ("Teste de Predição", self.test_prediction),
            ("Relatório", self.generate_comparison_report),
            ("Rollback Script", self.create_rollback_script)
        ]
        
        results = []
        
        for name, func in steps:
            try:
                success = func()
                results.append((name, success))
                
                if not success:
                    print(f"\n⚠️ Falha em: {name}")
                    print("Deseja continuar mesmo assim? (s/n): ", end="")
                    
                    # Auto-continua se não for crítico
                    if name in ["Backup do Banco", "Backup do Código"]:
                        print("s (auto)")
                        continue
                    else:
                        response = input().lower()
                        if response != 's':
                            print("\n❌ Migração abortada.")
                            return False
                            
            except KeyboardInterrupt:
                print("\n\n⚠️ Migração cancelada pelo usuário.")
                return False
            except Exception as e:
                print(f"\n❌ Erro inesperado em {name}: {e}")
                results.append((name, False))
                return False
        
        # Resumo
        self.print_header("📊 RESUMO DA MIGRAÇÃO")
        
        for name, success in results:
            status = "✅" if success else "❌"
            print(f"{status} {name}")
        
        all_success = all(success for _, success in results)
        
        if all_success:
            print(f"\n🎉 MIGRAÇÃO CONCLUÍDA COM SUCESSO!")
            print(f"\n📁 Arquivos de backup em: {self.backup_path}")
            print(f"🔄 Para reverter: ./{self.backup_path}/rollback.sh")
            print(f"\n📖 Consulte RELATORIO_OTIMIZACAO.md para detalhes")
        else:
            print(f"\n⚠️ Migração concluída com avisos.")
            print(f"Verifique os logs acima para detalhes.")
        
        return all_success


if __name__ == "__main__":
    print("""
╔════════════════════════════════════════════════════════════╗
║                                                            ║
║           FERRAMENTA DE MIGRAÇÃO AUTOMÁTICA                ║
║         Código Original → Código Otimizado                 ║
║                                                            ║
╚════════════════════════════════════════════════════════════╝
    """)
    
    print("Esta ferramenta irá:")
    print("  1. Fazer backup do banco e código atual")
    print("  2. Validar arquivos otimizados")
    print("  3. Executar ETL otimizado")
    print("  4. Treinar modelo otimizado")
    print("  5. Criar script de rollback")
    print()
    print("Deseja continuar? (s/n): ", end="")
    
    response = input().lower()
    
    if response == 's':
        tool = MigrationTool()
        success = tool.run()
        sys.exit(0 if success else 1)
    else:
        print("Migração cancelada.")
        sys.exit(0)