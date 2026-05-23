import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text

# Configuration
DB_URL = "postgresql+psycopg2://postgres:dbpassword@localhost:5432/postgres"
engine = create_engine(DB_URL)

def build_gold():
    print("🏆 Génération de la couche GOLD (Dataset ML)...")

    # Création du schéma GOLD
    with engine.connect() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS gold;"))
        conn.commit()
    # --------------------------------------

    # 1. Chargement des données Silver
    df_t = pd.read_sql("SELECT machine_id, timestamp, temperature_celsius FROM silver.temperature", engine)
    df_p = pd.read_sql("SELECT machine_id, timestamp, pressure_bar FROM silver.pression", engine)
    df_i = pd.read_sql("SELECT machine_id, incident_datetime FROM silver.incidents", engine)

    # 2. Resampling Horaire (Moyenne par heure)
    print("--- Agrégation temporelle par heure ---")
    df_t['timestamp'] = pd.to_datetime(df_t['timestamp'])
    df_p['timestamp'] = pd.to_datetime(df_p['timestamp'])
    
    # On crée une grille temporelle régulière pour chaque machine
    # On utilise groupby + resample pour éviter les trous temporels
    df_t_resampled = df_t.set_index('timestamp').groupby('machine_id').resample('1h')['temperature_celsius'].mean().reset_index()
    df_p_resampled = df_p.set_index('timestamp').groupby('machine_id').resample('1h')['pressure_bar'].mean().reset_index()
    
    df_gold = pd.merge(df_t_resampled, df_p_resampled, on=['machine_id', 'timestamp'], how='outer')

    # 3. Feature Engineering (Moyennes glissantes)
    print("--- Calcul des indicateurs (Rolling Features) ---")
    df_gold = df_gold.sort_values(['machine_id', 'timestamp'])
    
    # Température : Moyenne sur les 3 dernières heures
    df_gold['temp_rolling_mean_3h'] = df_gold.groupby('machine_id')['temperature_celsius'].transform(lambda x: x.rolling(3).mean())
    
    # Pression : Volatilité (Std) sur les 3 dernières heures
    df_gold['press_rolling_std_3h'] = df_gold.groupby('machine_id')['pressure_bar'].transform(lambda x: x.rolling(3).std())

    # 4. Target Generation (Look-ahead labeling)
    print("--- Marquage des cibles (Targets 1h, 3h, 6h) ---")
    df_i['incident_datetime'] = pd.to_datetime(df_i['incident_datetime'])
    
    # On marque les heures où un incident a eu lieu
    df_gold['has_incident_now'] = 0
    for _, row in df_i.iterrows():
        # On trouve l'heure la plus proche (au sol) dans df_gold
        mask = (df_gold['machine_id'] == row['machine_id']) & \
               (df_gold['timestamp'].dt.floor('h') == row['incident_datetime'].floor('h'))
        df_gold.loc[mask, 'has_incident_now'] = 1

    # On crée les cibles par décalage inverse (on regarde dans le futur)
    # target_1h = Incident dans la PROCHAINE heure
    df_gold['target_1h'] = df_gold.groupby('machine_id')['has_incident_now'].shift(-1).fillna(0).astype(int)
    
    # target_3h = Incident dans les 3 PROCHAINES heures (on prend le max des 3 prochains créneaux)
    df_gold['target_3h'] = df_gold.groupby('machine_id')['has_incident_now'].transform(
        lambda x: x.shift(-3).rolling(window=3, min_periods=1).max()
    ).fillna(0).astype(int)
    
    # target_6h = Incident dans les 6 PROCHAINES heures
    df_gold['target_6h'] = df_gold.groupby('machine_id')['has_incident_now'].transform(
        lambda x: x.shift(-6).rolling(window=6, min_periods=1).max()
    ).fillna(0).astype(int)

    # 5. Nettoyage final et Sauvegarde
    print("--- Nettoyage et Sauvegarde ---")
    # On enlève les lignes qui ont trop de NaNs (début de série)
    df_gold.dropna(subset=['temp_rolling_mean_3h'], inplace=True)
    # On remplace les NaNs restants (ex: press_rolling_std sur 1 ligne) par 0 ou interpolation
    df_gold.fillna(0, inplace=True)
    
    # Vidage de la table Gold avant insertion
    with engine.connect() as conn:
        # On essaie de vider les tables. Si elles n'existent pas, on ignore l'erreur.
        try:
            conn.execute(text("TRUNCATE TABLE gold.machine_features;"))
            conn.commit()
            print("Tables vidées avec succès.")
        except Exception as e:
            # On ne commit pas en cas d'erreur, et on continue (les tables seront créées par to_sql)
            print("Note: Les tables n'existaient pas encore ou n'ont pas pu être vidées. Continuation...")

    print(f"📥 Enregistrement de {len(df_gold)} lignes dans Gold...")
    cols_to_save = [
        'machine_id', 'timestamp', 'temp_rolling_mean_3h', 'press_rolling_std_3h',
        'target_1h', 'target_3h', 'target_6h'
    ]
    df_gold[cols_to_save].to_sql('machine_features', engine, schema='gold', if_exists='append', index=False)
    
    print("✅ Couche GOLD terminée. Dataset prêt pour le Machine Learning !")

if __name__ == "__main__":
    build_gold()
