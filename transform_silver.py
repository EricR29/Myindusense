import pandas as pd
import numpy as np
import hashlib
import re
from sqlalchemy import create_engine, text

# Configuration
DB_URL = "postgresql+psycopg2://postgres:dbpassword@localhost:5432/postgres"
engine = create_engine(DB_URL)


def clean_machine_id(m_id):
    if pd.isna(m_id): return m_id
    num = re.search(r'(\d+)', str(m_id))
    return f"MACH-{int(num.group(1)):02d}" if num else str(m_id)

def pseudonymize(name):
    if pd.isna(name) or str(name).lower() in ["unknown", "n/a"]: return "OP-UNKNOWN"
    return "OP-" + hashlib.md5(str(name).strip().encode()).hexdigest()[:8].upper()

def hash_badge(badge):
    if pd.isna(badge): return None
    return hashlib.sha256(str(badge).encode()).hexdigest()

def transform():
    print("🪄 Début de la transformation Bronze -> Silver...")

    # Création du schéma Silver
    with engine.connect() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS silver;"))
        conn.commit()
    # --------------------------------------

    print("🧹 Préparation des tables Silver...")
    with engine.connect() as conn:
        # On essaie de vider les tables. Si elles n'existent pas, on ignore l'erreur.
        try:
            conn.execute(text("TRUNCATE TABLE silver.incidents, silver.temperature, silver.pression, silver.machine CASCADE;"))
            conn.commit()
            print("Tables vidées avec succès.")
        except Exception as e:
            # On ne commit pas en cas d'erreur, et on continue (les tables seront créées par to_sql)
            print("Note: Les tables n'existaient pas encore ou n'ont pas pu être vidées. Continuation...")
    # --------------------------------------

    # --- 1. MACHINES ---
    print("📋 Nettoyage du référentiel machines...")
    df_m = pd.read_sql("SELECT * FROM bronze.machine", engine)
    df_m['machine_code'] = df_m['machine_code'].apply(clean_machine_id)
    df_m['max_daily_capacity'] = pd.to_numeric(df_m['max_daily_capacity'], errors='coerce')
    df_m['is_active'] = df_m['is_active'].astype(str).str.lower().map({'true': True, '1': True, 't': True, 'false': False, '0': False, 'f': False})
    df_m['is_active'] = df_m['is_active'].fillna(True).astype(bool)
    df_m['commissioning_date'] = pd.to_datetime(df_m['commissioning_date'])
    
    # CRITIQUE : Supprimer les doublons de machines après nettoyage des IDs
    df_m = df_m.drop_duplicates(subset=['machine_code'])
    df_m.to_sql('machine', engine, schema='silver', if_exists='append', index=False)
    valid_machines = df_m['machine_code'].unique()

    # --- 2. TEMPERATURE ---
    print("🌡️ Traitement des températures...")
    df_t = pd.read_sql("SELECT * FROM bronze.temperature", engine)
    df_t['machine_id'] = df_t['machine_id'].apply(clean_machine_id)
    df_t['timestamp'] = pd.to_datetime(df_t['timestamp'], format='mixed', utc=True)
    df_t['temperature'] = pd.to_numeric(df_t['temperature'], errors='coerce')
    df_t.loc[df_t['temperature'] > 70, 'temperature'] = (df_t['temperature'] - 32) * 5/9
    
    # Filtrer les machines inexistantes
    df_t = df_t[df_t['machine_id'].isin(valid_machines)]
    
    df_t = df_t.groupby(['machine_id', 'timestamp'])['temperature'].mean().reset_index()
    df_t = df_t.sort_values(['machine_id', 'timestamp'])
    df_t['temperature_celsius'] = df_t.groupby('machine_id')['temperature'].transform(lambda x: x.interpolate())
    df_t[['machine_id', 'timestamp', 'temperature_celsius']].to_sql('temperature', engine, schema='silver', if_exists='append', index=False)

    # --- 3. PRESSION ---
    print("⚙️ Traitement des pressions...")
    df_p = pd.read_sql("SELECT * FROM bronze.pression", engine)
    df_p['machine_id'] = df_p['machine_id'].apply(clean_machine_id)
    df_p['timestamp'] = pd.to_datetime(df_p['timestamp'], format='mixed', utc=True)
    df_p['pressure_bar'] = pd.to_numeric(df_p['pressure_bar'], errors='coerce')
    
    # Filtrer les machines inexistantes
    df_p = df_p[df_p['machine_id'].isin(valid_machines)]
    
    df_p = df_p.groupby(['machine_id', 'timestamp'])['pressure_bar'].mean().reset_index()
    df_p.to_sql('pression', engine, schema='silver', if_exists='append', index=False)

    # --- 4. INCIDENTS ---
    print("🛡️ Traitement des incidents...")
    df_i = pd.read_sql("SELECT * FROM bronze.incidents", engine)
    df_i['machine_id'] = df_i['machine_id'].apply(clean_machine_id)
    df_i['incident_datetime'] = pd.to_datetime(df_i['date'] + ' ' + df_i['time'], format='mixed', utc=True)
    df_i['operator_pseudonym'] = df_i['operator_name'].apply(pseudonymize)
    df_i['operator_badge_hash'] = df_i['operator_badge'].apply(hash_badge)
    df_i['severity'] = pd.to_numeric(df_i['severity'], errors='coerce')
    
    # Filtrer les incidents orphelins (machine inconnue) + Doublons d'ID incident
    df_i = df_i[df_i['machine_id'].isin(valid_machines)]
    df_i = df_i.drop_duplicates(subset=['incident_id'])
    
    cols = ['incident_id', 'incident_datetime', 'operator_pseudonym', 'machine_id', 'severity', 'operator_badge_hash', 'comment', 'shift']
    df_i[cols].to_sql('incidents', engine, schema='silver', if_exists='append', index=False)

    print("✅ Couche SILVER générée avec succès !")

if __name__ == "__main__":
    transform()
