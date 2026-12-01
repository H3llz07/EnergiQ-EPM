# ADR-0004 — Privacidad Estricta Local y Núcleo Sin LLMs Cloud

- **Estado:** Aceptada
- **Decisión:** Todo procesamiento sobre datos reales de EPM corre 100% local (`Sec. 13`). El explicador en lenguaje natural es determinista y local. Se descartan LiteLLM, DSPy, Jina AI y `gemini-decision-1` sobre datos reservados; OpenDataLoader PDF queda solo como utilitario CLI offline. Despliegues en Vercel/Render sirven únicamente `dataset_mode: "synthetic_demo"` salvo autorización escrita de EPM.
