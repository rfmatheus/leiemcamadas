# leiemcamadas

MVP em Python para implementar o método **Lei em Camadas** com:
- segmentação do documento (camada 0);
- extração estruturada das camadas 1–4;
- geração de saída JSON validável;
- geração de grafo DOT/Graphviz;
- metadados e hash para auditoria.

## Estrutura

- `leiemcamadas_api.py`: pipeline principal (API OpenAI + fallback heurístico).
- `data/documento_ppp.txt`: documento-base do estudo de caso.
- `outputs/resultado_validado.json`: saída estruturada.
- `outputs/grafo.dot`: grafo normativo em DOT.
- `outputs/metadata.json`: trilha de auditoria.
- `outputs/modo_execucao.txt`: `openai_api` ou `heuristico_sem_api`.

## Executar

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 leiemcamadas_api.py --input data/documento_ppp.txt --outdir outputs --model gpt-4.1-mini
```

> Se `OPENAI_API_KEY` estiver configurada, o script tenta usar API real.
> Se não estiver, executa fallback heurístico para não interromper o pipeline.
