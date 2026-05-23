from models import Base
import pandas as pd
from sqlalchemy import create_engine, text
from models import BronzeTemperature, BronzePressure, BronzeIncident, BronzeMachine

# Configuration de la connexion
DB_URL = "postgresql+psycopg2://postgres:dbpassword@localhost:5432/postgres"
engine = create_engine(DB_URL)

def ingest():
    print("🚀 Début de l'ingestion Bronze...")

    # --- AJOUT ICI : Création du schéma ---
    with engine.connect() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS bronze;"))
        conn.commit()
    # --------------------------------------

    # 1. Chargement des fichiers
    print("--- Chargement des fichiers plats ---")
    df_temp = pd.read_csv('datas/capteurs_temperature.csv', sep=';')
    df_press = pd.read_csv('datas/capteurs_pression.tsv', sep='\t')
    df_inc = pd.read_csv('datas/releves_incidents.csv', sep=',')
    
    # 2. Ingestion Température
    print(f"📥 Ingestion de {len(df_temp)} lignes de température...")
    df_temp.to_sql('temperature', engine, schema='bronze', if_exists='append', index=False)

    # 3. Ingestion Pression
    print(f"📥 Ingestion de {len(df_press)} lignes de pression...")
    df_press.to_sql('pression', engine, schema='bronze', if_exists='append', index=False)

    # 4. Ingestion Incidents
    print(f"📥 Ingestion de {len(df_inc)} incidents...")
    df_inc.to_sql('incidents', engine, schema='bronze', if_exists='append', index=False)

    # 5. Ingestion du référentiel Machine (SQL)
    print("📥 Ingestion du référentiel machines...")
    with open('datas/machine.sql', 'r', encoding='utf-8') as f:
        sql_commands = f.read()
        
        # Approche plus propre : On définit le search_path au début du script SQL
        # Cela évite de faire des replace complexes et risqués
        sql_commands = f"SET search_path TO bronze;\n" + sql_commands
        
        with engine.connect() as conn:
            conn.execute(text(sql_commands))
            conn.commit()

    print("✅ Ingestion Bronze terminée avec succès !")

if __name__ == "__main__":
    ingest()
