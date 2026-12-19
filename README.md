# Campus RAG Learning Assistant

**English** · [简体中文](README.zh-CN.md)

**Education prototype · FastAPI · Chinese course materials**

Can a student check where an answer came from? Try the bundled introductory Python course. Each retrieved passage links an answer back to a document, chapter and excerpt.

## Run a class locally

Use a fresh Python virtual environment. The default mode uses feature hashing and extractive answers, so no provider key is needed after installing dependencies.

```bash
git clone https://github.com/junanxx9527-rgb/campus-rag-learning-assistant.git
cd campus-rag-learning-assistant
python -m pip install -r requirements.txt
python run.py
```

Open [the classroom](http://127.0.0.1:8000/). For the local demo, use `student` or `teacher` with password `123456`.

1. Ask `列表和字典有什么区别？` (“How do lists and dictionaries differ?”).
2. Compare the returned excerpt with [the bundled notes](data/sample). Inspect which section the retriever chose.
3. Record a mistake and review the suggested concept and practice passage.

## Limits for a classroom pilot

Use sample data only. Replace demonstration accounts and review access controls before introducing student records. If you enable a remote model or embeddings in [.env.example](.env.example), course content may leave your machine. Evaluate retrieval and diagnosis with instructors before using the reports for teaching decisions.

[API documentation while running](http://127.0.0.1:8000/docs) · [Retrieval components](backend/rag) · [Services](backend/services)

---

No standard license is declared here. Please contact the maintainer before redistribution or commercial use.
