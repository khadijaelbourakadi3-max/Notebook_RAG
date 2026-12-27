import streamlit as st
from rag import Notebook, load_file, load_url

st.set_page_config(page_title="Carnet local", layout="wide")

with st.sidebar:
    st.title("Carnet local")
    name = st.text_input("Nom du carnet", "default")
    if st.session_state.get("name") != name:
        st.session_state.update(name=name, nb=Notebook(name), history=[], quiz=[], notes="")
    nb = st.session_state.nb

    files = st.file_uploader("Documents", type=["pdf", "docx", "txt", "md"], accept_multiple_files=True)
    url = st.text_input("Lien web ou PDF ")
    use_graph = st.checkbox("Construire le graphe ", False)
    if st.button("Ajouter les sources", type="primary"):
        bar = st.progress(0.0)
        jobs = [(f.name, lambda f=f: load_file(f.name, f.getvalue())) for f in files or []]
        if url:
            jobs.append((url, lambda: load_url(url.strip())))
        if not jobs:
            st.warning("Choisissez un fichier ou collez un lien.")
        for label, load in jobs:
            try:
                n = nb.add(load(), use_graph, bar.progress)
                st.success(f"{label} : {n} passages ajoutés")
            except Exception as e:
                st.error(f"{label} : {e}")

    sources = nb.sources()
    st.subheader("Sources")
    for s in sources:
        st.write(s)

if not sources:
    st.info("Ajoutez un document ou un lien dans le panneau de gauche pour commencer.")
    st.stop()

chat, notes, quiz, graph = st.tabs(["Discussion", "Notes", "Quiz", "Graphe"])

with chat:
    box = st.container(height=500)
    for m in st.session_state.history:
        box.chat_message(m["role"]).write(m["content"])
    if q := st.chat_input("Posez une question sur vos documents"):
        box.chat_message("user").write(q)
        try:
            stream, docs = nb.answer(q, st.session_state.history)
            with box.chat_message("assistant"):
                reply = st.write_stream(stream)
                with st.expander("Passages utilisés"):
                    for i, d in enumerate(docs, 1):
                        page = d.metadata.get("page", "")
                        st.caption(f"[{i}] {d.metadata['source']} {f'p. {page}' if page else ''}")
                        st.write(d.page_content[:400])
            st.session_state.history += [{"role": "user", "content": q},
                                         {"role": "assistant", "content": reply}]
        except Exception as e:
            st.error(f"Le modèle ne répond pas. Vérifiez la clé API et le quota. ({e})")

with notes:
    src = st.selectbox("Source", sources, key="notes_src")
    if st.button("Générer les notes"):
        with st.spinner("Rédaction..."):
            st.session_state.notes = nb.notes(src)
    if st.session_state.notes:
        st.markdown(st.session_state.notes)
        st.download_button("Télécharger les notes", st.session_state.notes, "notes.md")

with quiz:
    src = st.selectbox("Source", sources, key="quiz_src")
    n = st.slider("Nombre de questions", 3, 10, 5)
    if st.button("Générer le quiz"):
        with st.spinner("Préparation du quiz..."):
            try:
                st.session_state.quiz = nb.quiz(src, n)
                st.session_state.qid = st.session_state.get("qid", 0) + 1
                if not st.session_state.quiz:
                    st.warning("Quiz illisible. Relancez la génération.")
            except ValueError:
                st.warning("Quiz illisible. Relancez la génération.")
    for i, item in enumerate(st.session_state.quiz):
        choice = st.radio(f"{i + 1}. {item['question']}", range(4), index=None,
                          format_func=lambda k, o=item["options"]: o[k],
                          key=f"q{st.session_state.qid}_{i}")
        if choice is not None:
            if choice == item["answer"]:
                st.success(f"Correct. {item.get('explanation', '')}")
            else:
                st.error(f"Réponse : {item['options'][item['answer']]}. {item.get('explanation', '')}")

with graph:
    g = nb.graph()
    st.write(f"{g.number_of_nodes()} concepts, {g.number_of_edges()} relations")
    if g.number_of_edges():
        top = {n for n, _ in sorted(g.degree, key=lambda x: -x[1])[:30]}
        esc = lambda s: s.replace("\\", " ").replace('"', "'")
        lines = [f'"{esc(a)}" -> "{esc(b)}" [label="{esc(d["rel"])}"];'
                 for a, b, d in g.edges(data=True) if a in top and b in top]
        st.graphviz_chart("digraph { rankdir=LR; " + " ".join(lines) + " }")
