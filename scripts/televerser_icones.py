## By j6hf - televerser_icones.py
## Pas de betises avec mon bot

import asyncio
import os
import json
import sys
from pathlib import Path

import discord

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.env import charger_env

charger_env()
DOSSIER = ROOT / "assets" / "icons" / "pack"
SORTIE = ROOT / "assets" / "icons" / "icons.json"


async def main():
    token = (os.environ.get("TOKEN") or "").strip()
    if not token:
        raise SystemExit("TOKEN manquant dans le .env")

    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    fichiers = sorted(DOSSIER.glob("*.png"))
    if not fichiers:
        raise SystemExit("Aucun PNG dans icons/ : mets tes icônes dans assets/icons/pack.")
    print(f"{len(fichiers)} PNG trouvés, démarrage de l'upload...")

    client = discord.Client(intents=discord.Intents.none())

    @client.event
    async def on_ready():
        try:
            existants = {e.name: str(e) for e in await client.fetch_application_emojis()}
            print(f"{len(existants)} emoji(s) d'application déjà présents.")
            mapping = dict(existants)
            for f in fichiers:
                nom = f.stem.lower()
                print(f" -> {nom} ...", flush=True)
                if nom in mapping:
                    print(f"  = {nom} déjà en ligne : {mapping[nom]}")
                    continue
                data = f.read_bytes()
                if len(data) > 256 * 1024:
                    print(f"  ! {nom} trop lourd ({len(data)} o), ignoré.")
                    continue
                try:
                    emoji = await client.create_application_emoji(name=nom, image=data)
                    mapping[nom] = str(emoji)
                    print(f"  + {nom} uploadé : {emoji}")
                except discord.HTTPException as e:
                    print(f"  ! {nom} échec HTTP : {e}")
                except Exception as e:
                    import traceback as _tb
                    print(f"  ! {nom} ERREUR : {type(e).__name__} : {e}")
                    _tb.print_exc()
            mapping = {f.stem.lower(): mapping[f.stem.lower()] for f in fichiers if f.stem.lower() in mapping}
            SORTIE.write_text(json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"icons.json écrit ({len(mapping)} icônes). Redémarre le bot.")
        finally:
            await client.close()

    await client.start(token)


if __name__ == "__main__":
    asyncio.run(main())

