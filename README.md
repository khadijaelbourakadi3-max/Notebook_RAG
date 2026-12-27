# Carnet local

## Installation
1. Créez une clé sur Google AI Studio, puis un fichier `.env` contenant `GOOGLE_API_KEY=votre_cle`.
2. `python -m venv .venv` puis activez l’environnement.
3. `pip install -r requirements.txt`
4. `streamlit run app.py`

## Architecture
    Fichier / lien Springer -> texte -> passages
        |-> embeddings -> Chroma
        |-> LLM -> triplets -> graphe (NetworkX, graph.json)
    Question -> recherche vectorielle + voisins du graphe -> LLM -> réponse citée

## Limites
- Springer : sans accès ouvert, la page ne donne souvent qu’un aperçu. Importez alors le PDF obtenu légalement.
- Les PDF scannés demandent un OCR (non inclus).
- Le graphe fait un appel LLM par passage : comptez du temps pour un livre.
- Notes et quiz portent sur 8 passages répartis dans la source, pas sur tout le texte.
