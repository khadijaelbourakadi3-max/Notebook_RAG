import hashlib, io, json, os, re, time
from pathlib import Path
from urllib.parse import urlparse

import networkx as nx
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from docx import Document as Docx
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

load_dotenv()
LLM = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
EMB = os.getenv("EMBED_MODEL", "gemini-embedding-001")
# environ 9 appels/minute ; à ajuster selon votre quota
LIMITER = InMemoryRateLimiter(requests_per_second=float(os.getenv("LLM_RPS", "0.15")), max_bucket_size=3)


def load_file(name, data):
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        return [Document(page_content=p.extract_text() or "", metadata={"source": name, "page": i + 1})
                for i, p in enumerate(PdfReader(io.BytesIO(data)).pages)]
    if ext == ".docx":
        text = "\n".join(p.text for p in Docx(io.BytesIO(data)).paragraphs)
    else:
        text = data.decode("utf-8", errors="ignore")
    return [Document(page_content=text, metadata={"source": name})]


def load_url(url):
    if urlparse(url).scheme not in ("http", "https"):
        raise ValueError("Collez un lien commençant par http:// ou https://")
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    if "pdf" in r.headers.get("content-type", ""):
        name = url.split("?")[0].rstrip("/").split("/")[-1]
        return load_file(name if name.lower().endswith(".pdf") else name + ".pdf", r.content)
    soup = BeautifulSoup(r.text, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else url
    body = soup.find("article") or soup.find("main") or soup
    for tag in body(["script", "style", "nav", "aside", "footer"]):
        tag.decompose()
    text = "\n".join(e.get_text(" ", strip=True) for e in body.find_all(["h1", "h2", "h3", "p", "li"]))
    if not text:
        raise ValueError("Aucun texte lisible. Téléchargez le PDF et importez-le.")
    return [Document(page_content=text, metadata={"source": title, "url": url})]


class Notebook:
    def __init__(self, name="default"):
        self.dir = Path("data_api") / (re.sub(r"[^\w-]", "_", name) or "default")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.llm = ChatGoogleGenerativeAI(model=LLM, rate_limiter=LIMITER)
        self.json_llm = ChatGoogleGenerativeAI(model=LLM, rate_limiter=LIMITER,
                                               response_mime_type="application/json")
        self.vs = Chroma(collection_name="chunks", persist_directory=str(self.dir),
                         embedding_function=GoogleGenerativeAIEmbeddings(model=EMB))
        self.graph_file = self.dir / "graph.json"
        self.triples = json.loads(self.graph_file.read_text("utf-8")) if self.graph_file.exists() else []

    def graph(self):
        g = nx.MultiDiGraph()
        for s, rel, o, cid in self.triples:
            g.add_edge(s, o, rel=rel, chunk=cid)
        return g

    def sources(self):
        return sorted({m["source"] for m in self.vs.get()["metadatas"]})

    def add(self, docs, build_graph=True, progress=lambda x: None):
        chunks = RecursiveCharacterTextSplitter(chunk_size=1200, chunk_overlap=150).split_documents(docs)
        unique = {hashlib.sha1((c.metadata["source"] + c.page_content).encode()).hexdigest(): c for c in chunks}
        if not unique:
            raise ValueError("Aucun texte extrait (PDF scanné ?).")
        self._index(unique, progress)
        if build_graph:
            done = {t[3] for t in self.triples}
            try:
                for i, (cid, c) in enumerate(unique.items()):
                    if cid not in done:
                        self._extract(cid, c.page_content)
                    progress((i + 1) / len(unique))
            finally:
                self.graph_file.write_text(json.dumps(self.triples, ensure_ascii=False), "utf-8")
        return len(unique)

    def _index(self, unique, progress):
        # quota gratuit : 100 textes/minute, on envoie par lots de 80
        known = set(self.vs.get(ids=list(unique))["ids"])
        todo = [(i, c) for i, c in unique.items() if i not in known]
        for start in range(0, len(todo), 80):
            if start:
                time.sleep(61)
            batch = todo[start:start + 80]
            for attempt in range(4):
                try:
                    self.vs.add_documents([c for _, c in batch], ids=[i for i, _ in batch])
                    break
                except Exception as e:
                    if "429" not in str(e) or attempt == 3:
                        raise
                    time.sleep(61)
            progress((start + len(batch)) / len(todo))

    def _extract(self, cid, text):
        prompt = ('Extract up to 8 key relations from the text. Reply in JSON: '
                  '{"triples": [["subject", "relation", "object"]]}')
        try:
            out = self.json_llm.invoke([SystemMessage(content=prompt), HumanMessage(content=text)])
            for t in json.loads(out.text).get("triples", []):
                if len(t) == 3 and all(t):
                    s, r, o = (str(x).strip().lower() for x in t)
                    self.triples.append([s, r, o, cid])
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass  # réponse mal formée : on ignore ce passage

    def retrieve(self, question):
        docs = self.vs.similarity_search(question, k=4)
        q, g = question.lower(), self.graph()
        hits = [n for n in g if len(n) > 2 and re.search(rf"\b{re.escape(n)}\b", q)]
        edges = []
        for n in hits:
            edges += list(g.out_edges(n, data=True)) + list(g.in_edges(n, data=True))
        edges = edges[:20]
        seen = {d.page_content for d in docs}
        ids = list({e[2]["chunk"] for e in edges})[:3]
        if ids:
            extra = self.vs.get(ids=ids)
            docs += [Document(page_content=t, metadata=m)
                     for t, m in zip(extra["documents"], extra["metadatas"]) if t not in seen]
        facts = "\n".join(f"{s} -[{d['rel']}]-> {o}" for s, o, d in edges)
        return docs, facts

    def answer(self, question, history):
        docs, facts = self.retrieve(question)
        context = "\n\n".join(f"[{i + 1}] {d.page_content}" for i, d in enumerate(docs))
        system = ("Réponds dans la langue de la question, uniquement à partir du contexte. "
                  "Cite les passages avec [n]. Si la réponse est absente, dis-le.\n\n"
                  f"Contexte :\n{context}\n\nRelations du graphe :\n{facts}")
        past = [(HumanMessage if m["role"] == "user" else AIMessage)(content=m["content"]) for m in history[-6:]]
        stream = self.llm.stream([SystemMessage(content=system), *past, HumanMessage(content=question)])
        return (c.text for c in stream), docs

    def _sample(self, source, n=8):
        texts = self.vs.get(where={"source": source})["documents"]
        step = max(1, len(texts) // n)
        return "\n\n".join(texts[::step][:n])

    def notes(self, source):
        return self.llm.invoke([
            SystemMessage(content="Rédige en français des notes de révision en Markdown : idées clés, "
                                  "définitions, résumé. N'utilise que le texte fourni."),
            HumanMessage(content=self._sample(source))]).text

    def quiz(self, source, n=5):
        system = (f"Crée {n} questions à choix multiples en français à partir du texte. Réponds en JSON : "
                  '{"questions": [{"question": "", "options": ["", "", "", ""], "answer": 0, "explanation": ""}]}'
                  " où answer est l'index (0 à 3) de la bonne option.")
        out = self.json_llm.invoke([SystemMessage(content=system), HumanMessage(content=self._sample(source))])
        items = json.loads(out.text).get("questions", [])
        return [q for q in items if q.get("question") and len(q.get("options", [])) == 4
                and q.get("answer") in range(4)]
