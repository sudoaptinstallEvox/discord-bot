## By j6hf - renommer.py
## Pas de betises avec mon bot

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
EXTENSIONS = {".py", ".js", ".html", ".json", ".md"}
IGNORES = {".git", ".venv", "venv", "save", "node_modules", "scripts"}


def main():
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        raise SystemExit('Utilisation : python scripts/renommer.py "Nom du bot"')
    nom = sys.argv[1].strip()
    if any(c in nom for c in "<>&\"'\\{}"):
        raise SystemExit("Evite les guillemets, chevrons et accolades dans le nom.")
    total = 0
    for fichier in RACINE.rglob("*"):
        chemin = fichier.relative_to(RACINE)
        if not fichier.is_file() or fichier.suffix not in EXTENSIONS or IGNORES & set(chemin.parts):
            continue
        texte = fichier.read_text(encoding="utf-8")
        if "MonBot" in texte:
            fichier.write_text(texte.replace("MonBot", nom), encoding="utf-8", newline="\n")
            total += 1
    print(f"{total} fichiers modifiés")


if __name__ == "__main__":
    main()
