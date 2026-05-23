# MyIndusense - Projet d'Intelligence Artificielle Industrielle

Ce projet a pour objectif d'analyser les données issues de capteurs industriels (température, pression) et de les croiser avec des relevés d'incidents afin d'alimenter un modèle de machine learning prédictif.

## Architecture des données (Couche Bronze)

Dans l'approche Data Lakehouse / Medallion Architecture, les données sont d'abord ingérées à l'état brut dans une couche **Bronze**. Afin d'éviter les erreurs d'import (liées aux formats de dates hétérogènes ou aux identifiants incohérents), les données des capteurs et des incidents sont stockées au format texte (`TEXT` ou `VARCHAR`).

Voici le diagramme conceptuel de cette couche Bronze :

```mermaid
erDiagram
    %% Le référentiel (importé depuis machine.sql) possède déjà un typage fort
    bronze_machine {
        VARCHAR(16) machine_code PK
        DATE commissioning_date
        INTEGER max_daily_capacity
        VARCHAR(32) model
        VARCHAR(16) production_line
        VARCHAR(16) location
        VARCHAR(8) criticality
        BOOLEAN is_active
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    %% Tables issues des fichiers plats (tout en TEXT pour l'ingestion brute)
    bronze_temperature {
        TEXT machine_id "Ex: MACH-01"
        TEXT timestamp "Contient les inversions Jour/Mois"
        TEXT temperature "Peut contenir du Fahrenheit"
    }

    bronze_pression {
        TEXT machine_id "Ex: MACH_01 (avec underscore)"
        TEXT timestamp "Format mixte (Standard / ISO 8601)"
        TEXT pressure_bar 
    }

    bronze_incidents {
        TEXT incident_id 
        TEXT date
        TEXT time
        TEXT operator_name "Peut être NULL"
        TEXT machine_id "Ex: M-06, M_07, M-3"
        TEXT severity "Contient des 4 et 5 inattendus"
        TEXT operator_badge "Peut être NULL"
        TEXT comment "Peut être NULL"
        TEXT shift
    }

    %% Relations logiques (Non appliquées techniquement en base Bronze)
    bronze_machine ||--o{ bronze_temperature : "mesure (lien conceptuel)"
    bronze_machine ||--o{ bronze_pression : "mesure (lien conceptuel)"
    bronze_machine ||--o{ bronze_incidents : "subit (lien conceptuel)"
```

## Modélisation des données (Couche Silver)

Contrairement à la couche Bronze qui agit comme une zone d'atterrissage brute (Landing Zone), la couche **Silver** est une véritable base de données relationnelle typée, nettoyée et standardisée. C'est ici que l'on applique les règles métier et que les relations mathématiques (Clés Étrangères) entre les tables sont activées.

Voici le diagramme de l'architecture Silver :

```mermaid
erDiagram
    %% La table machine sert de référentiel strict (Foreign Keys)
    silver_machine {
        VARCHAR(16) machine_code PK
        DATE commissioning_date
        INTEGER max_daily_capacity
        VARCHAR(32) model
        VARCHAR(16) production_line
        VARCHAR(16) location
        VARCHAR(8) criticality
        BOOLEAN is_active
    }

    %% Tables nettoyées, dédoublonnées, sans valeurs aberrantes
    silver_temperature {
        VARCHAR(16) machine_id PK, FK "Format MACH-XX forcé"
        TIMESTAMPTZ timestamp PK "Dates standardisées, inversions corrigées"
        FLOAT temperature_celsius "Unité standardisée, Nulls gérés"
    }

    silver_pression {
        VARCHAR(16) machine_id PK, FK "Format MACH-XX forcé"
        TIMESTAMPTZ timestamp PK "Dates standardisées"
        FLOAT pressure_bar 
    }

    silver_incidents {
        VARCHAR(32) incident_id PK
        TIMESTAMPTZ incident_datetime "Fusion de la Date et de l'Heure"
        VARCHAR(64) operator_pseudonym "Anonymisé (RGPD)"
        VARCHAR(16) machine_id FK "Format MACH-XX forcé"
        INTEGER severity "Vérifié"
        VARCHAR(64) operator_badge_hash "Haché (RGPD)"
        TEXT comment 
        VARCHAR(16) shift "matin, apres-midi, nuit"
    }

    %% Relations FORTES (Contraintes physiques en base)
    silver_machine ||--o{ silver_temperature : "possède des relevés"
    silver_machine ||--o{ silver_pression : "possède des relevés"
    silver_machine ||--o{ silver_incidents : "a subi"
```

### Étapes de transformation (Bronze ➡️ Silver)

Pour obtenir cette couche Silver qualifiée, les traitements suivants (pipelines ETL/ELT) doivent être appliqués aux données de la couche Bronze :

1. **Anonymisation (Conformité RGPD)** : Pseudonymisation du nom de l'opérateur et hachage (ex: SHA-256) du badge opérateur dans la table des incidents pour protéger les données à caractère personnel (DCP).
2. **Nettoyage des Identifiants (Clés Étrangères)** : Standardisation de tous les `machine_id` au format `MACH-XX` via des expressions régulières (Regex) pour permettre les jointures avec le référentiel.
3. **Dédoublonnage (Primary Keys)** : Suppression des lignes strictement identiques. Pour les conflits sur un même capteur à un même instant `T`, application d'une règle métier (ex: moyenne des deux valeurs). Cela permet d'activer la clé primaire composite `(machine_id, timestamp)`.
4. **Standardisation Temporelle** : Conversion des dates au format ISO `TIMESTAMPTZ` (Timestamp avec Timezone) en gérant spécifiquement les inversions connues des jours et mois.
5. **Conversion des Unités** : Détection des anomalies de température (ex: > 70) et conversion présumée de Fahrenheit vers Celsius `(F - 32) * 5/9`.

### 🛠️ Options de gestion des valeurs manquantes (Nulls)
Nous avons détecté **132 relevés vides** dans les données de température. Au lieu de les supprimer (ce qui créerait un "trou" chronologique pénalisant pour le Machine Learning), plusieurs stratégies de remplissage (Imputation) peuvent être envisagées pour créer différentes "versions" de la couche Silver à tester :

- **Option A : Forward Fill (ffill)** : Remplacer la valeur manquante par la dernière température connue pour cette machine. Utile si l'on considère que la température évolue par paliers lents et a tendance à stagner.
- **Option B : Interpolation Linéaire** : Tracer une ligne mathématique entre la température précédente et la température suivante, et y placer le point manquant. Très efficace pour représenter une courbe de chauffe ou de refroidissement constante (c'est l'approche la plus courante pour des capteurs industriels).
- **Option C : Imputation par Moyenne Mobile (Rolling Mean)** : Utiliser la moyenne glissante des *X* dernières heures pour combler le trou. Idéal pour lisser le bruit et éviter qu'un pic très ponctuel n'influence l'imputation.

## Modélisation des données (Couche Gold - Prêt pour l'IA)

La couche **Gold** (ou Feature Store) est spécifiquement conçue pour l'ingestion par les algorithmes de Machine Learning. Contrairement à la couche Silver qui est normalisée et centrée sur l'entité (une table = un concept), la table Gold est généralement un grand tableau plat dénormalisé où chaque ligne correspond à un instant `T` pour une machine donnée, enrichi de "Features" (variables prédictives) et de "Targets" (variables à prédire).

### 1. Stratégie de Labeling (Définition de la Cible / Target)
Notre objectif est la **maintenance prédictive**. Plutôt que de simplement constater une panne, l'IA doit l'anticiper. Pour trouver le meilleur équilibre opérationnel, nous adoptons une méthode **multi-horizon**. Pour chaque instant `T`, nous créons 3 colonnes cibles :
- `target_1h` : Vaut 1 si un incident survient entre `T` et `T + 1h`, sinon 0.
- `target_3h` : Vaut 1 si un incident survient entre `T` et `T + 3h`, sinon 0.
- `target_6h` : Vaut 1 si un incident survient entre `T` et `T + 6h`, sinon 0.

#### Comparatif des Horizons de Prédiction (Avantages / Inconvénients)
| Horizon | Avantages | Inconvénients | Cas d'usage métier idéal |
| :--- | :--- | :--- | :--- |
| **1 Heure** | - Signaux capteurs très clairs et évidents.<br>- Précision de l'IA quasiment parfaite. | - Temps de réaction extrêmement court.<br>- Risque d'arrêt de production inévitable si la réparation est longue. | Pannes très soudaines ou blocages physiques inévitables. |
| **3 Heures** | - Bon équilibre entre certitude du modèle et anticipation. | - L'IA sera légèrement moins confiante qu'à 1H. | Gestion tactique : permet de finir le lot en cours avant d'intervenir. |
| **6 Heures** | - Permet une réelle planification proactive des équipes de maintenance.<br>- Aucune interruption brutale. | - Les signaux précurseurs sont très faibles.<br>- Risque accru de "Faux Positifs" (fausses alertes). | Usures progressives, surchauffes lentes, dérives moteur ou micro-fuites. |

### 2. Feature Engineering (L'art de créer des variables)
Un algorithme d'arbres de décision (XGBoost, Random Forest) n'a pas la notion du temps de base. Lui fournir uniquement la température à l'instant `T` est inefficace. Il faut "résumer le passé" récent de la machine à l'instant `T` en créant des indicateurs mathématiques temporels :
- **Tendances (Moyennes glissantes)** : Ex: Température moyenne sur les 3 et 6 dernières heures.
- **Volatilité (Écart-type / Std)** : Ex: Variation de la pression sur les 3 dernières heures. Une forte instabilité (Yoyo) est souvent le symptôme précurseur d'un problème mécanique.
- **Dynamique (Gradients/Dérivées)** : Ex: La vitesse à laquelle la température augmente (différence entre l'heure actuelle et l'heure précédente).

### 3. Points de vigilance stricts pour l'apprentissage du Modèle
- **Fuite de données temporelle (Data Leakage)** : Lors de la construction des modèles, il est **strictement interdit** de mélanger aléatoirement les données (Train/Test Split classique). Le découpage doit être temporel (ex: entraîner sur Août 2025 à Janvier 2026, tester sur Février 2026) pour que l'IA n'apprenne pas en regardant dans le futur. De même, les moyennes glissantes doivent utiliser des fenêtres calculées uniquement vers le passé (alignement à droite).
- **Déséquilibre des classes (Data Imbalance)** : Sur des milliers de relevés horaires, nous n'avons recensé que 283 incidents. Le dataset sera composé à plus de 99% de la classe `0` (Machine saine). Des techniques de rééquilibrage seront nécessaires pour que l'IA ne devienne pas fainéante (utilisation du paramètre `scale_pos_weight` dans XGBoost, ou génération de données synthétiques avec `SMOTE`).
- **Période d'aveuglement post-panne** : Les relevés de capteurs enregistrés *pendant* l'intervention d'un technicien ou dans l'heure suivant le redémarrage de la machine sont souvent instables. Ces périodes spécifiques devront être exclues de la base d'apprentissage pour ne pas biaiser le modèle.
