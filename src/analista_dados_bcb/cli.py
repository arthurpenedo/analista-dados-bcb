"""Linha de comando: coletar, perguntar, benchmark."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import duckdb

from . import __version__, db, llm


def _coletar(args) -> int:
    from . import coleta

    con = db.conectar(args.banco)
    t = time.time()
    contagens = coleta.coletar_tudo(con)
    for tabela, n in contagens.items():
        print(f"{tabela}: {n} linhas")
    print(f"coleta em {time.time() - t:.1f}s -> {args.banco}")
    return 0


def _perguntar(args) -> int:
    from .responder import formatar, perguntar

    r = perguntar(args.banco, " ".join(args.pergunta), args.motor, args.modelo)
    print(formatar(r))
    return 0 if r.ok else 1


def _benchmark(args) -> int:
    from . import benchmark

    if args.motor == "ollama" and not llm.ollama_disponivel():
        print("Ollama não está rodando em localhost:11434 (instale em ollama.com e rode `ollama pull "
              f"{args.modelo}`).")
        return 2
    itens = benchmark.rodar(args.banco, args.motor, args.modelo)
    texto = benchmark.resumo(itens)
    print(texto)
    if args.saida:
        Path(args.saida).parent.mkdir(parents=True, exist_ok=True)
        with Path(args.saida).open("w", encoding="utf-8") as f:
            f.write(f"# Benchmark ({args.motor}" + (f", {args.modelo}" if args.motor == "ollama" else "") + ")\n\n")
            f.write("```\n" + texto + "\n```\n")
    if args.html:
        Path(args.html).parent.mkdir(parents=True, exist_ok=True)
        with Path(args.html).open("w", encoding="utf-8") as f:
            f.write(benchmark.pagina_html(itens, args.motor))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="analista-dados-bcb", description=__doc__)
    p.add_argument("--version", action="version", version=f"analista-dados-bcb {__version__}")
    p.add_argument("--banco", default="bcb.duckdb", help="arquivo DuckDB (padrão: bcb.duckdb)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("coletar", help="baixa SGS e Olinda do BCB para o DuckDB").set_defaults(fn=_coletar)

    def com_motor(sp):
        sp.add_argument("--motor", choices=["regras", "ollama", "auto"], default="regras")
        sp.add_argument("--modelo", default=llm.MODELO_PADRAO, help="modelo do Ollama")

    pp = sub.add_parser("perguntar", help="responde uma pergunta em português")
    pp.add_argument("pergunta", nargs="+")
    com_motor(pp)
    pp.set_defaults(fn=_perguntar)
    pb = sub.add_parser("benchmark", help="mede o acerto nas perguntas de referência")
    pb.add_argument("--saida", help="grava o resultado num .md")
    pb.add_argument("--html", help="grava a página de demo (pergunta, SQL gerado, certo/errado)")
    com_motor(pb)
    pb.set_defaults(fn=_benchmark)
    args = p.parse_args(argv)
    if args.cmd == "perguntar" and not " ".join(args.pergunta).strip():
        print("Escreva a pergunta (ela veio vazia).", file=sys.stderr)
        return 2
    if args.cmd == "coletar":
        banco = Path(args.banco)
        if banco.is_dir() or any(a.is_file() for a in banco.parents):
            print(f"--banco precisa ser um arquivo dentro de uma pasta, não {args.banco}.", file=sys.stderr)
            return 2
        banco.parent.mkdir(parents=True, exist_ok=True)  # `--banco dados/bcb.duckdb` sem a pasta
    if args.cmd != "coletar" and not Path(args.banco).is_file():
        print(f"Banco não encontrado: {args.banco}. Rode `analista-dados-bcb coletar` antes.", file=sys.stderr)
        return 2
    for opcao in ("saida", "html"):
        destino = getattr(args, opcao, None)
        if destino and Path(destino).is_dir():
            print(f"--{opcao} aponta para uma pasta ({destino}); informe um arquivo.", file=sys.stderr)
            return 2
        if destino and any(a.is_file() for a in Path(destino).parents):
            print(f"--{opcao} passa por um arquivo ({destino}); informe um caminho dentro de uma pasta.",
                  file=sys.stderr)
            return 2
    try:
        return args.fn(args)
    except (duckdb.CatalogException, duckdb.IOException):  # sem tabelas, ou arquivo que não é DuckDB
        print(f"O banco {args.banco} não tem as tabelas do BCB (ou não é um DuckDB). Rode `analista-dados-bcb --banco {args.banco} "
              "coletar` antes.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
