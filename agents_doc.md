# 📝 Documentation Équipe — 5 Agents EcoCert

> Guide simple pour comprendre le workflow des 5 agents IA du projet EcoCert Factory AI.

---

## 🎯 Vue d'Ensemble

L'IA analyse les dossiers d'usines en 5 étapes. Chaque agent a **un seul job**, produit du **JSON validé**, et passe le relais au suivant.

```
PDF Standard → [Agent 1] → critères en cache
                              ↓
PDF Rapport → [Agent 2] → émissions extraites
                              ↓
PDFs + CSV  → [Agent 3] → vérifications + incohérences
                              ↓
               [Agent 4] → score 0-100 + décision
                              ↓
               [Agent 5] → rapport expliqué
```

---

## 🤖 Les 5 Agents en Bref

### Agent 1 — Extracteur de Standard
- **Job** : Lit un PDF de réglementation, extrait les seuils (NOx, SO₂, PM)
- **Quand** : 1 seule fois par standard (au moment de sa création)
- **Output** : 
```json 
{
    "status": "success",
    "message": "Agent 1 completed. Criteria extracted and stored.",
    "standard_id": 1,
    "version_number": 1,
    "extracted_criteria": {
        "standard_name": "ENVIRONMENTAL, HEALTH, AND SAFETY GUIDELINES CEMENT AND LIME MANUFACTURING",
        "sector": "cement and lime manufacturing",
        "pollutants": {
            "NOx": 600.0,
            "SO2": 400.0,
            "PM": 100.0
        },
        "permit_required": true,
        "inspection_required": true,
        "additional_pollutants": {
            "HCl": 10.0,
            "HF": null,
            "TOC": null
        },
        "additional_requirements": [
            "Implementing controls for the volatile heavy metal content in the input materials and waste fuels through monitoring and materials selection",
            "For high concentrations of volatile heavy metals (in particular, mercury), selective dust shuttling or ‘bleeding’ of mercury-enriched kiln dust, combined with sorbent injection, can be used to achieve the guideline value or lower."
        ]
    }
}
```

- **Stockage** : En cache dans `standard_version.extracted_criteria`

### Agent 2 — Extracteur d'Émissions
- **Job** : Lit le rapport d'émission de l'usine, extrait les valeurs déclarées
- **Quand** : À chaque analyse de dossier
- **Output** : 
```json 
{
{
  "factory_id": 10,
  "emissions": [
    {
      "pollutant": "NOx",
      "value": 350,
      "unit": "mg/Nm3",
      "period": "2024",
      "source_document": "emission_report",
      "source_page": 3
    }
  ]
}
}
```
- **⚠️** : Garde les valeurs **telles que déclarées** par l'usine (ne convertit pas)

### Agent 3 — Vérificateur de Documents
- **Job** : Lit permis, capteurs CSV, inspection ; **compare** avec Agent 2
- **Quand** : Après Agent 2
- **Output** : 
```json 
{
    {
  "documents": [
    {
      "type": "permit",
      "status": "valid",
      "expiry_date": "2027-12-31",
      "source_key": "permits/abc.pdf"
    },
    {
      "type": "inspection_report",
      "status": "non_compliant",
      "violations": ["Maintenance CEMS non documentée Q3 2023"]
    }
  ],
  "inconsistencies": [
    {
      "type": "value_mismatch",
      "pollutant": "NOx",
      "declared": 150,
      "measured": 320,
      "severity": "critical"
    }
  ],
  "documentary_status": "needs_review"
}
}
```
- **⚠️** : **Ne modifie jamais** les valeurs de l'Agent 2 — signale juste les écarts

### Agent 4 — Calculateur de Score
- **Job** : Compare émissions (Agent 2) aux seuils (Agent 1) + vérifications (Agent 3)
- **Quand** : Après Agent 3
- **Output** : 
```json 
{
    {
  "overall_score": 92,  // 0-100
  "score_breakdown": {
    "pollutants": 37,
    "coherence": 20,
    "permit": 15,
    "additional": 10,
    "inspection": 10,
    "history": 0
  },
  "compliant": ["NOx", "SO2", "PM"],
  "non_compliant": [],
  "needs_review": [],
  "decision": "Certified",  // Certified | Conditional | Rejected
  "bloquant_criteria": []
}
}
```
- **⚠️** : Calcul **déterministe en Python** — le LLM n'invente rien

### Agent 5 — Rédacteur de Rapport
- **Job** : Prend les outputs 1-4, rédige un rapport clair et explicable
- **Quand** : En dernier
- **Output** : 
```json
{
  "analysis": [
    "Atlas Cement respects all NOx, SO₂, PM thresholds...",
    "Permit valid until 2027, no violations in inspection"
  ],
  "inconsistencies": [],
  "score": 92,
  "recommendation": "favorable",  // favorable | conditionnelle | defavorable
  "decision_mapping": "Certified",
  "conclusion": "Atlas Cement meets all Gold Eco Label requirements..."
}
```
- **⚠️** : Se base **uniquement** sur les résultats précédents — n'invente aucune donnée

---

## 🛠️ Stack Technique Commune

| Élément | Valeur |
|---|---|
| **LLM** | Ollama + **Mistral 7B** (commun à toute l'équipe) |
| **Framework** | CrewAI |
| **Validation** | Pydantic v2 |
| **Parsing PDF** | pdfplumber |
| **Température** | 0.1 (Agents 1, 2, 3, 4) / 0.3 (Agent 5 — rapport) |

---

## 📋 Règles Partagées (à respecter)

### 1. Noms de polluants — TOUJOURS ces clés exactes
```
NOx, SO2, PM
```
(Pas de "NOX", pas de "SO₂", pas de "pm" — exactement ces 3 chaînes)

### 2. Valeurs manquantes — `null`, jamais 0
```json
"HCl": null  ← ✅ polluant non mesuré
"HCl": 0     ← ❌ ambigu (0 = mesuré à 0 ou non mesuré ?)
```

### 3. Unités — mg/Nm³ par défaut
Si l'usine utilise une autre unité (ppm, g/m³), **garde la valeur originale** + l'unité, ne convertis pas.

### 4. Sources — Citer le document + page
```json
"source_document": "emission_report",
"source_page": 3
```

### 5. Pas d'invention
- LLM ne crée **aucune valeur** non présente dans les documents
- Si info manquante → `null` + flag `"needs_review": true`

---

## 🗃️ Où Sont Stockés les Outputs

| Agent | Lieu de stockage | Table DB |
|---|---|---|
| 1 | Cache (1 fois) | `standard_version.extracted_criteria` |
| 2 | Par analyse | `analysis.agent_2_output` (JSONB) |
| 3 | Par analyse | `analysis.agent_3_output` (JSONB) |
| 4 | Par analyse | `analysis.score_global` + `analysis.recommandation` |
| 5 | Par analyse | `analysis.rapport` (texte) |
| Tous | Traçabilité | `execution_agent` (1 ligne par agent par analyse) |

---

## ✅ Checklist Avant de Coder un Agent

- [ ] Lire ce doc en entier
- [ ] Vérifier les noms de champs JSON avec l'équipe
- [ ] Tester avec un seul PDF d'exemple avant d'intégrer

---

## 🎯 Règle d'Or

> **Le LLM extrait et explique, il ne décide pas.**
> La décision finale (Certified/Rejected) est calculée en Python par l'Agent 4, validée par l'admin.

---

## 📚 Pour Aller Plus Loin

- Code reference : `backend/app/agents/`
- Prompts : `backend/app/agents/prompts/`
- Schémas Pydantic : `backend/app/agents/output_schemas/`
- Test data : `test_data/applications/` (5 usines fictives)
- Données attendues : `test_data/ground_truth.json`

---