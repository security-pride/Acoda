#!/usr/bin/env python3
"""Converte un file .py nella sua versione "stringify" (come JSON.stringify di JS)."""

import argparse
import json
import sys
from pathlib import Path


def stringify(testo: str) -> str:
    # ensure_ascii=False: accenti, emoji ecc. restano invariati, come in JS
    return json.dumps(testo, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Genera un .txt con il contenuto di un file .py in formato stringify."
    )
    parser.add_argument("input", type=Path, help="file .py da convertire")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="file .txt di destinazione (default: <nome_input>.txt)",
    )
    args = parser.parse_args()

    if args.input.suffix.lower() != ".py":
        parser.error("il file di input deve avere estensione .py")

    output = args.output or args.input.with_suffix(".txt")
    if output.resolve() == args.input.resolve():
        parser.error("il file di output non può coincidere con quello di input")

    try:
        # read_bytes + decode conserva i fine riga originali (\r\n resta \r\n)
        sorgente = args.input.read_bytes().decode("utf-8")
        output.write_text(stringify(sorgente), encoding="utf-8")
    except UnicodeDecodeError:
        sys.exit(f"Errore: {args.input} non è un file UTF-8 valido.")
    except OSError as e:
        sys.exit(f"Errore: {e}")

    print(f"Creato: {output}")


if __name__ == "__main__":
    main()
