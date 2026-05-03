#!/usr/bin/env python3
"""MVP Lei em Camadas com extração estruturada e geração de grafo DOT.

Uso:
  python leiemcamadas_api.py --input data/documento_ppp.txt --outdir outputs --model gpt-4.1-mini
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROMPT_TEMPLATE = """
Você é um analista jurídico-técnico. Execute o método "Lei em Camadas".

TAREFA:
1) Segmente o texto em trechos curtos numerados.
2) Extraia camada_1 (normas citadas diretamente no texto).
3) Extraia camada_2 (normas/dispositivos relacionados às normas da camada_1).
4) Extraia camada_3 (princípios jurídicos aplicáveis).
5) Gere camada_4 (alertas de aderência normativa com nível 0-4).

REGRAS:
- Diferencie: citacao_expressa, inferencia, hipotese_verificacao_humana.
- Sempre inclua evidencias com ids dos trechos.
- Responda APENAS JSON válido no schema abaixo.

SCHEMA:
{
  "trechos": [{"id": "T-001", "texto": "..."}],
  "camada_1": [{"nome": "...", "tipo": "lei|constituicao|decreto|outro", "base": "citacao_expressa|inferencia|hipotese_verificacao_humana", "evidencias": ["T-001"]}],
  "camada_2": [{"nome": "...", "relacao": "regulamenta|complementa|depende_de|fundamenta", "base": "citacao_expressa|inferencia|hipotese_verificacao_humana", "evidencias": ["T-001"]}],
  "camada_3": [{"principio": "...", "evidencias": ["T-001"]}],
  "camada_4": [{"id": "A-001", "trecho_id": "T-001", "principio": "...", "artigo_relacionado": "...", "norma_relacionada": "...", "justificativa": "...", "nivel_alerta": 0, "recomendacao": "..."}]
}

TEXTO:
"""


@dataclass
class RunMetadata:
    timestamp_utc: str
    model: str
    temperature: float
    algorithm_version: str
    document_sha256: str


def chunk_text(text: str, max_chars: int = 700) -> list[dict[str, str]]:
    sents = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks: list[dict[str, str]] = []
    buf = ""
    idx = 1
    for s in sents:
        if len(buf) + len(s) + 1 <= max_chars:
            buf = f"{buf} {s}".strip()
        else:
            chunks.append({"id": f"T-{idx:03d}", "texto": buf})
            idx += 1
            buf = s
    if buf:
        chunks.append({"id": f"T-{idx:03d}", "texto": buf})
    return chunks


def heuristic_extract(text: str) -> dict[str, Any]:
    trechos = chunk_text(text)
    joined = "\n".join(t["texto"] for t in trechos)
    norms = []
    if re.search(r"Constitui..o Federal|CF/88|art\.\s*37", joined, re.I):
        norms.append({"nome": "Constituição Federal de 1988", "tipo": "constituicao", "base": "citacao_expressa", "evidencias": ["T-001"]})
    if re.search(r"14\.133|Lei n.?\s*14\.133", joined):
        norms.append({"nome": "Lei nº 14.133/2021", "tipo": "lei", "base": "citacao_expressa", "evidencias": ["T-001"]})
    if re.search(r"PPP|parceria público-privada", joined, re.I):
        norms.append({"nome": "Lei nº 11.079/2004 (PPP)", "tipo": "lei", "base": "inferencia", "evidencias": ["T-001"]})

    principios = [
        "legalidade", "publicidade", "eficiência", "motivação", "planejamento", "competitividade", "transparência", "economicidade"
    ]
    camada3 = [{"principio": p, "evidencias": ["T-001"]} for p in principios if re.search(p, joined, re.I)]
    if not camada3:
        camada3 = [{"principio": "legalidade", "evidencias": ["T-001"]}]

    camada2 = [
        {"nome": "Princípios do art. 5º da Lei 14.133/2021", "relacao": "fundamenta", "base": "inferencia", "evidencias": ["T-001"]},
        {"nome": "Dever de motivação e planejamento da contratação", "relacao": "complementa", "base": "inferencia", "evidencias": ["T-001"]},
    ]

    alerts = [
        {"id": "A-001", "trecho_id": "T-001", "principio": "competitividade", "artigo_relacionado": "CF/88 art. 37; Lei 14.133/2021 art. 5º", "norma_relacionada": "Lei nº 14.133/2021", "justificativa": "Exigências técnicas precisam demonstrar pertinência e proporcionalidade.", "nivel_alerta": 2, "recomendacao": "Verificar motivação expressa e impacto concorrencial."},
        {"id": "A-002", "trecho_id": "T-001", "principio": "publicidade", "artigo_relacionado": "CF/88 art. 37", "norma_relacionada": "Constituição Federal de 1988", "justificativa": "Rastreabilidade documental deve estar completa para auditoria.", "nivel_alerta": 2, "recomendacao": "Conferir anexos, estudos e histórico de revisões."},
    ]
    return {"trechos": trechos, "camada_1": norms, "camada_2": camada2, "camada_3": camada3, "camada_4": alerts}


def call_openai(model: str, temperature: float, text: str) -> dict[str, Any]:
    from openai import OpenAI

    client = OpenAI()
    prompt = PROMPT_TEMPLATE + "\n" + text
    resp = client.responses.create(
        model=model,
        temperature=temperature,
        input=[{"role": "user", "content": [{"type": "input_text", "text": prompt}]}],
    )
    raw = resp.output_text
    return json.loads(raw)


def build_dot(result: dict[str, Any]) -> str:
    lines = ["digraph LeiEmCamadas {", "rankdir=LR;"]
    lines += [
        'C0 [label="Camada 0: documento analisado"];',
        'C1 [label="Camada 1: normas citadas diretamente"];',
        'C2 [label="Camada 2: normas relacionadas"];',
        'C3 [label="Camada 3: princípios jurídicos"];',
        'C4 [label="Camada 4: alertas"];',
        'C0 -> C1 [label="cita/pressupõe"];',
        'C1 -> C2 [label="expande"];',
        'C2 -> C3 [label="fundamenta"];',
        'C3 -> C4 [label="gera alerta"];',
    ]
    for n in result.get("camada_1", []):
        node = re.sub(r"[^a-zA-Z0-9_]", "_", n["nome"])[:40]
        lines.append(f'{node} [shape=box,label="{n["nome"]}"];')
        lines.append(f"C1 -> {node};")
    lines.append("}")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--outdir", default="outputs")
    ap.add_argument("--model", default="gpt-4.1-mini")
    ap.add_argument("--temperature", type=float, default=0.1)
    args = ap.parse_args()

    text = Path(args.input).read_text(encoding="utf-8")
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)

    used_openai = False
    try:
        result = call_openai(args.model, args.temperature, text)
        used_openai = True
    except Exception:
        result = heuristic_extract(text)

    meta = RunMetadata(
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        model=args.model,
        temperature=args.temperature,
        algorithm_version="v1.0.0",
        document_sha256=sha,
    )

    (out / "resultado_validado.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "metadata.json").write_text(json.dumps(asdict(meta), ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "grafo.dot").write_text(build_dot(result), encoding="utf-8")
    (out / "modo_execucao.txt").write_text("openai_api" if used_openai else "heuristico_sem_api", encoding="utf-8")
    print(f"OK: arquivos gerados em {out} (modo={'openai_api' if used_openai else 'heuristico_sem_api'})")


if __name__ == "__main__":
    main()
