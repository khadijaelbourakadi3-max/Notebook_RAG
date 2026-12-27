# Notebook RAG

Application de type NotebookLM : importez des documents ou des liens, discutez avec eux, générez des notes et des quiz. Elle utilise LangChain, Chroma, un graphe NetworkX, Streamlit et l’API Gemini.

## Prérequis
- Python et Git installés
- Une clé API créée sur [Google AI Studio](https://aistudio.google.com)

## Installation (Windows, cmd)
```bat
git clone https://github.com/khadijaelbourakadi3-max/Notebook_RAG.git
cd Notebook_RAG
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
>.env echo GOOGLE_API_KEY=votre_cle
```

Sous Linux ou macOS, activez avec `source .venv/bin/activate` et créez le fichier avec `echo "GOOGLE_API_KEY=votre_cle" > .env`.

## Lancement
```bat
streamlit run app.py
```
L’application s’ouvre sur http://localhost:8501.

## Tester
1. Donnez un nom au carnet.
2. Importez un PDF court, ou collez `https://arxiv.org/pdf/1602.04938`. Décochez le graphe, puis cliquez sur **Ajouter les sources**.
3. **Discussion** : demandez « Comment LIME explique-t-il une prédiction ? » (pour l’article ci-dessus).
4. **Notes** : cliquez sur **Générer les notes**.
5. **Quiz** : cliquez sur **Générer le quiz**.
6. **Graphe** : importez un document court avec l’option du graphe cochée, dans un nouveau carnet.

## Problèmes fréquents
- **Erreur 429** : quota gratuit atteint. Attendez, puis réessayez.
- **Erreur 503 sur Springer** : le site ne répond pas. Réessayez plus tard ou importez un PDF.

## Limites
- Les PDF scannés ne sont pas lus.
- Les notes et les quiz portent sur 8 passages au maximum.
- Avec le niveau gratuit de l’API, évitez les documents confidentiels.


