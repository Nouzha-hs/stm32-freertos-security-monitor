# Détection d'Anomalies et Sécurité des Systèmes Embarqués Temps Réel (STM32 + FreeRTOS)

[![STM32](https://img.shields.io/badge/Platform-STM32F401RE-blue.svg)](https://www.st.com/)
[![RTOS](https://img.shields.io/badge/RTOS-FreeRTOS-green.svg)](https://www.freertos.org/)
[![Python](https://img.shields.io/badge/Python-3.8%2B-yellow.svg)](https://www.python.org/)
[![TinyML](https://img.shields.io/badge/AI-TinyML%20%2F%20TFLite-orange.svg)](https://www.tensorflow.org/lite)
[![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)

Projet complet d'analyse, d'expérimentation et de sécurisation d'un système embarqué temps réel sous **FreeRTOS** sur microcontrôleur **STM32 NUCLEO-F401RE**.

Ce projet démontre concrètement l'impact des attaques par déni de service (saturation CPU / DoS) sur le respect des échéances critiques (*deadlines* et *jitter*), implémente un moniteur de charge CPU avec double canal d'alerte (matérielle locale + passerelle SOC Python avec e-mail SMTP & journalisation CSV), et intègre une détection d'anomalies comportementales par **TinyML** en temps réel.

---

## 📑 Table des matières
1. [Contexte et Problématique](#-contexte-et-problématique)
2. [Architecture du Système](#-architecture-du-système)
3. [Matériel et Prérequis](#-matériel-et-prérequis)
4. [Organisation du Dépôt](#-organisation-du-dépôt)
5. [Résultats Expérimentaux & Captures](#-résultats-expérimentaux--captures)
6. [Module TinyML (Détection Intelligente)](#-module-tinyml-détection-intelligente)
7. [Installation, Démarrage et Tests](#-installation-démarrage-et-tests)
8. [Support de Soutenance](#-support-de-soutenance)

---

## 🎯 Contexte et Problématique

Dans les systèmes embarqués critiques (automobile, aéronautique, médical, industrie), les tâches doivent respecter des contraintes de temps strictes. Un dépassement d'échéance (*deadline miss*) peut entraîner une défaillance matérielle ou humaine critique.

### Le dilemme Temps Réel vs Sécurité :
* **Tâche critique en priorité basse / mal protégée :** Une attaque DoS sature le CPU et bloque la tâche critique (`jitter_max` ≈ 2 s, `deadline_miss` > 200).
* **Tâche critique en priorité temps réel (`osPriorityRealtime`) :** L'ordonnanceur préemptif de FreeRTOS protège la tâche critique (`jitter_max` ≤ 24 µs, `deadline_miss = 0`). Cependant, l'attaque reste **totalement invisible** sans télémétrie ni surveillance active.
* **Solution implémentée :**
  1. **Isolation par ordonnancement temps réel** + mesure du jitter cycle par cycle via le compteur matériel **DWT** (*Data Watchpoint and Trace*).
  2. **Surveillance atomique de la charge CPU** via le *FreeRTOS Idle Hook* (`vApplicationIdleHook` / section critique `taskENTER_CRITICAL()`).
  3. **Double canal d'alerte dès `CPU ≥ 80%`** :
     - **Alerte locale immédiate** : Buzzer piézoélectrique / LED sur GPIO (`PB0`).
     - **Alerte distante & SOC PC** : Trame UART (`ALERT,<cpu>`) ➔ Dashboard SOC Tkinter (`gui_dashboard.py`) / Passerelle CLI (`serial_alert_bridge.py`) ➔ E-mail SMTP TLS & audit CSV (`alerts_history.csv`).
  4. **Détection comportementale TinyML** : Évaluation en direct via réseau de neurones compact (`15 -> 16 -> 8 -> 1`), capable de repérer aussi bien les attaques DoS massives que les anomalies furtives.

---

## 🏛 Architecture du Système

```mermaid
flowchart TD
    subgraph STM32 ["Nœud Embarqué STM32F401RE (FreeRTOS)"]
        Crit["Tâche Critique (osPriorityRealtime)<br/>Période: 10ms | Mesure Jitter DWT"]
        Att["Tâche Attaque / DoS (attack_sim.c / Bouton B1)<br/>Saturation CPU 100%"]
        Idle["Idle Hook (vApplicationIdleHook)<br/>Comptage atomique d'inactivité"]
        Mon["Moniteur CPU (cpu_monitor.c)<br/>Calcul CPU% & Seuil (80%)"]

        Idle --> Mon
    end

    subgraph HardwareAlert ["Alerte Matérielle Locale"]
        Buzzer["Buzzer Piézo / LED (GPIO PB0)"]
    end

    subgraph PC ["Passerelle SOC & TinyML (Python)"]
        Parser["Parseur Unifié (telemetry_parser.py)"]
        Dashboard["Dashboard SOC Tkinter (gui_dashboard.py)"]
        Bridge["Passerelle CLI & SMTP (serial_alert_bridge.py)"]
        TinyML["Pont TinyML Live (tinyml_live_bridge.py)<br/>MLP 15→16→8→1"]
        Audit["Journal Forensic (alerts_history.csv)"]
    end

    Mon -- "CPU ≥ 80%" --> Buzzer
    Mon -- "UART 115200 bauds (ALERT,100 / cpu=...)" --> Parser
    Parser --> Dashboard
    Parser --> Bridge
    Parser --> TinyML
    Bridge --> Audit
    Dashboard --> Audit
```

---

## 🛠 Matériel et Prérequis

* **Microcontrôleur :** Carte **STM32 NUCLEO-F401RE** (Cortex-M4 @ 84 MHz, compatible STM32F4-Discovery / Blue Pill).
* **Connexion :** Câble USB (alimentation, programmation ST-LINK et port série virtuel UART2 à 115200 bauds).
* **Composant d'alerte :** Buzzer piézoélectrique 3.3V/5V ou LED sur broche `PB0` (voir [`docs/guide_cablage.html`](docs/guide_cablage.html)).
* **Environnement logiciel :**
  * **STM32CubeIDE** avec FreeRTOS (CMSIS-OS).
  * **Python 3.8+** (`pyserial`, `numpy`, `pandas`, `scikit-learn`, et optionnellement `tensorflow` pour l'export TFLite).

---

## 📁 Organisation du Dépôt

```text
Projet SI_2/
├── firmware/                          # Code C embarqué STM32 & FreeRTOS
│   ├── Core/
│   │   ├── Inc/
│   │   │   ├── security_tasks.h       # Constantes temps réel, seuils et prototypes
│   │   │   └── model_data.h           # Modèle TinyML exporté en tableau C
│   │   └── Src/
│   │       ├── critical_task.c        # Tâche critique 10ms & calcul jitter DWT
│   │       ├── attack_sim.c           # Simulation d'attaque DoS (saturation CPU)
│   │       └── cpu_monitor.c          # Mesure CPU atomique, buzzer GPIO & trames UART
│   ├── Projet_SI/                     # Projet complet STM32CubeIDE (.ioc, HAL, FreeRTOS)
│   └── README.md
├── pc_client/                         # Supervision PC, Dashboard SOC & Pont TinyML
│   ├── telemetry_parser.py            # Parseur UART unifié (cpu, jitter, miss/deadline_miss, ALERT)
│   ├── gui_dashboard.py               # Dashboard SOC temps réel (Tkinter, graphe CPU, logs)
│   ├── serial_alert_bridge.py         # Passerelle CLI, alerte e-mail SMTP TLS & audit CSV
│   ├── tinyml_live_bridge.py          # Inférence TinyML en direct connectée à la carte STM32
│   ├── mock_stm32_sender.py           # Émetteur série simulé pour tests sans carte physique
│   ├── config.json.example            # Modèle de configuration port COM et SMTP
│   └── requirements.txt
├── ml_perspective/                    # Pipeline IA / TinyML (Entraînement & Export C)
│   ├── train_anomaly_model.py         # Entraînement Keras / Scikit-Learn + métriques JSON
│   ├── convert_tflite.py              # Quantification int8 TFLite & génération model_data.h
│   ├── dataset_sample.csv             # Jeu de données officiel (1000 lignes, 15 features)
│   ├── scaler_params.h                # Paramètres de normalisation StandardScaler en C
│   └── requirements.txt
├── tests/                             # Suite de tests unitaires & d'intégration
│   └── test_security_monitor.py       # Tests parseur, cooldown, TinyML et export C TFLite
├── presentation/                      # Supports de soutenance complets
│   ├── presentation_animee.html       # Présentation interactive HTML5 animée (prête pour l'oral)
│   ├── rapport_demo.tex               # Rapport technique LaTeX complet
│   ├── slides_content.md              # Contenu structuré des 10 diapositives
│   └── figures/                       # Captures d'écran intégrées
├── docs/                              # Guides de câblage et résultats expérimentaux
│   ├── guide_cablage.html             # Schéma de câblage Nucleo + Buzzer
│   ├── putty_results/capture_demo.png
│   ├── dashboard_results/capture_dashboard_soc.png
│   └── tinyml_results/capture_tinyml_live.png
├── LICENSE                            # Licence MIT
└── README.md                          # Documentation principale
```

---

## 📊 Résultats Expérimentaux & Captures

Les essais menés sur la carte **NUCLEO-F401RE** mettent en évidence trois régimes distincts :

| Scénario | Configuration | Résultat mesuré (UART / PuTTY) |
| :--- | :--- | :--- |
| **1. Régime Nominal** | Aucune attaque active | `CPU = 1%`, `jitter_max = 0 à 24 µs`, `deadline_miss = 0`. Déterminisme temps réel parfait. |
| **2. Attaque Non Protégée** | Tâche critique en priorité basse (`osPriorityBelowNormal`) | Saturation totale : `jitter_max = 1 999 691 µs` (~2 s), `deadline_miss = 202`. Système paralysé. |
| **3. Protection + Moniteur** | `osPriorityRealtime` + Moniteur seuil (`80%`) | Déclenchement immédiat `ALERT,100` / `cpu=87%`, buzzer actif, e-mail envoyé. **La tâche critique garde `jitter_max = 12 µs` et `deadline_miss = 0`**. |

### Captures de démonstration

| Console PuTTY (STM32 physique) | Dashboard SOC (Tkinter) | Inférence TinyML en Direct |
| :---: | :---: | :---: |
| ![PuTTY Demo](docs/putty_results/capture_demo.png) | ![SOC Dashboard](docs/dashboard_results/capture_dashboard_soc.png) | ![TinyML Live](docs/tinyml_results/capture_tinyml_live.png) |

---

## 🧠 Module TinyML (Détection Intelligente)

Pour dépasser la simple détection par seuil statique (inefficace face aux attaques furtives à faible empreinte CPU), un classifieur neuronal compact a été conçu et évalué :

* **Entrées (15 caractéristiques) :** `Power_W`, `CPU_Usage_%`, `Mem_Usage_MB`, 7 appels système encodés (*execve, read, write, open, close, ioctl, mmap*) et 5 noms de processus.
* **Architecture :** Réseau dense compact `15 ➔ 16 (ReLU) ➔ 8 (ReLU) ➔ 1 (Sigmoïde)`.
* **Performances mesurées sur `dataset_sample.csv` (800 train / 200 test) :**
  * **Précision globale (Accuracy) :** `98.00 %`
  * **ROC-AUC :** `0.9863`
  * **Matrice de confusion :** `[[182, 0], [4, 14]]` — **0 faux positif** (Précision classe Attaque = `100%`, Rappel = `78%`, F1-score = `0.88`).
* **Déploiement embarqué :** Quantification int8 via `convert_tflite.py` et export complet en tableau C (`model_data.h` + `scaler_params.h`).

---

## 🚀 Installation, Démarrage et Tests

### 1. Installer les dépendances Python
```bash
cd pc_client
pip install -r requirements.txt
# Pour le module TinyML (entraînement & inférence live) :
pip install -r ../ml_perspective/requirements.txt
```

### 2. Lancer la supervision PC (avec carte STM32 ou en simulation)
```bash
# Interface graphique SOC (avec bouton Mode Démo / Simulation intégré)
python pc_client/gui_dashboard.py

# Passerelle CLI + alertes SMTP (ajouter --simulate sans carte physique)
python pc_client/serial_alert_bridge.py --simulate

# Inférence TinyML en direct (ajouter --simulate sans carte physique)
python pc_client/tinyml_live_bridge.py --simulate
```

### 3. Entraîner le modèle TinyML et exécuter les tests automatisés
```bash
# Entraînement & évaluation du modèle (génère ml_perspective/model_metrics.json)
python ml_perspective/train_anomaly_model.py

# Suite de tests unitaires (parseur UART, cooldown, TinyML, export C TFLite)
python -m unittest discover -s tests -v
```

### 4. Flasher la carte STM32
1. Ouvrez `firmware/Projet_SI` dans **STM32CubeIDE**.
2. Vérifiez l'activation de **FreeRTOS** (`vApplicationIdleHook`) et de **USART2** (115200 bauds).
3. Compilez et flashez sur votre carte **NUCLEO-F401RE**.

---

## 🎓 Support de Soutenance

Tous les supports pour l'oral sont disponibles dans `presentation/` :
* **[`presentation/presentation_animee.html`](presentation/presentation_animee.html)** : Diaporama interactif HTML5 animé (ouvrable dans n'importe quel navigateur).
* **[`presentation/rapport_demo.tex`](presentation/rapport_demo.tex)** : Rapport technique LaTeX détaillé.
* **[`presentation/slides_content.md`](presentation/slides_content.md)** : Trame textuelle complète des 10 diapositives.

---

## 📄 Licence

Ce projet est sous licence MIT — voir le fichier [LICENSE](LICENSE) pour plus de détails.
