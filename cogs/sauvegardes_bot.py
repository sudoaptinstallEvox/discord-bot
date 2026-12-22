## By j6hf - sauvegardes_bot.py
## Pas de betises avec mon bot

import hashlib
import json
import re
import shutil
import time
import traceback
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core import stockage as storage
from core.chemins import DATA_FILES, ROOT, asset_path
from core import server_store
from core.base_serveur import (
    _is_link,
    checkpoint_server_database,
    restore_server_database,
)

BACKUP_ROOT = ROOT / "save" / "bot_backups"

RACINE = Path(__file__).resolve().parent.parent
NOM_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
CAP_SAUVEGARDES = 10
EXCLUS = ("token", "secret", "password", "motdepasse")
MAX_BACKUP_FILE_BYTES = 64 * 1024 * 1024


def _pret(chemin: Path) -> bool:
    try:
        return chemin.is_file() and ".corrompu-" not in chemin.name and not chemin.name.endswith(".tmp")
    except Exception:
        return False


def _est_suivi(chemin: Path) -> bool:
    try:
        bas = chemin.name.lower()
        if _is_link(chemin) or any(mot in bas for mot in EXCLUS):
            return False
        return _pret(chemin) and chemin.stat().st_size <= MAX_BACKUP_FILE_BYTES
    except Exception:
        return False


def _dans_racine_sans_lien(chemin: Path, racine: Path) -> bool:
    try:
        racine = racine.resolve()
        courant = chemin
        while courant != racine:
            if _is_link(courant):
                return False
            if courant.parent == courant:
                return False
            courant = courant.parent
        return chemin.resolve().is_relative_to(racine)
    except (OSError, RuntimeError, ValueError):
        return False


def _relative_backup_valide(relatif: Path) -> bool:
    if relatif.is_absolute() or relatif.drive or ".." in relatif.parts or len(relatif.parts) != 2:
        return False
    dossier, nom = relatif.parts
    if dossier not in {"configuration", "state", "security", "backups"}:
        return False
    if Path(nom).name != nom or nom not in DATA_FILES:
        return False
    categorie = DATA_FILES[nom]
    attendu = ("configuration" if categorie == "config" else
               "security" if categorie in ("security", "archive/security") else
               "backups" if categorie == "backups" else "state")
    return dossier == attendu


def _fichiers_json_surs(racine: Path) -> list[Path]:
    result = []
    pending = [racine]
    while pending and len(result) < 10000:
        dossier = pending.pop()
        if _is_link(dossier) or not _dans_racine_sans_lien(dossier, racine):
            continue
        try:
            enfants = list(dossier.iterdir())
        except OSError:
            continue
        for enfant in enfants:
            if _is_link(enfant) or not _dans_racine_sans_lien(enfant, racine):
                continue
            if enfant.is_dir():
                pending.append(enfant)
            elif enfant.is_file() and enfant.suffix.casefold() == ".json":
                result.append(enfant)
                if len(result) >= 10000:
                    break
    return result


def _dossier_pour_json(nom: str) -> str:
    categorie = DATA_FILES.get(nom)
    if categorie == "config":
        return "configuration"
    if categorie in ("security", "archive/security"):
        return "security"
    if categorie == "backups":
        return "backups"
    return "state"


def _exporter_donnees_guild(guild_id: int) -> Path:
    racine = BACKUP_ROOT / str(int(guild_id)) / "live"
    if racine.exists():
        shutil.rmtree(racine, ignore_errors=True)
    racine.mkdir(parents=True, exist_ok=True)
    for nom in DATA_FILES:
        valeur = server_store.load_guild_dataset(nom, str(int(guild_id)))
        if valeur is None:
            continue
        dossier = racine / _dossier_pour_json(nom)
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / nom).write_text(
            json.dumps(valeur, ensure_ascii=False, indent=2), encoding="utf-8")
    source_images = asset_path("tickets")
    if source_images.is_dir():
        destination_images = racine / "assets" / "tickets"
        destination_images.mkdir(parents=True, exist_ok=True)
        prefixe = f"{int(guild_id)}_"
        for image in source_images.iterdir():
            if image.is_file() and not _is_link(image) and image.name.startswith(prefixe):
                try:
                    shutil.copy2(image, destination_images / image.name)
                except OSError:
                    pass
    return racine


def dossier_serveur(guild_id: int) -> Path:
    target = BACKUP_ROOT / str(int(guild_id)) / "snapshots"
    if _is_link(target):
        raise ValueError("Dossier de snapshots symbolique refusé.")
    return target


def fichiers_suivis(guild_id: int) -> list:
    racine = _exporter_donnees_guild(guild_id)
    sources = []
    for nom in ("configuration", "state", "security", "backups"):
        dossier = racine / nom
        if dossier.is_dir() and not _is_link(dossier):
            sources.extend(p for p in _fichiers_json_surs(dossier) if _est_suivi(p))
    return sorted(sources)


def _sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(65536), b""):
            h.update(bloc)
    return h.hexdigest()


def lister(guild_id: int) -> list:
    try:
        dossier = dossier_serveur(guild_id)
        if not dossier.is_dir():
            return []
        return sorted(
            (d.name for d in dossier.iterdir()
             if d.is_dir() and not _is_link(d) and NOM_RE.fullmatch(d.name)
             and (d / "manifest.json").is_file() and not _is_link(d / "manifest.json")
             and (d / "manifest.json").resolve().parent == d.resolve()),
            reverse=True)
    except Exception:
        return []


def _purger(guild_id: int):
    try:
        for nom in lister(guild_id)[CAP_SAUVEGARDES:]:
            shutil.rmtree(dossier_serveur(guild_id) / nom, ignore_errors=True)
    except Exception:
        pass


def creer(guild_id: int | None = None) -> tuple:
    if guild_id is None:
        raise ValueError("Un identifiant de serveur est obligatoire.")
    checkpoint_server_database(guild_id)
    racine_export = _exporter_donnees_guild(guild_id)
    dossier = dossier_serveur(guild_id)
    try:
        dossier.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        raise PermissionError(f"dossier inaccessible : {e}")
    base = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    dest = dossier / base
    for i in range(1, 100):
        if not dest.exists():
            break
        dest = dossier / f"{base}-{i:02d}"
    manifest = {"date": int(time.time()), "fichiers": {}}
    if guild_id is not None:
        manifest["gid"] = int(guild_id)
    try:
        dest.mkdir(parents=True, exist_ok=False)
    except Exception as e:
        raise PermissionError(f"création impossible : {e}")
    for src in fichiers_suivis(guild_id):
        try:
            relatif = src.relative_to(racine_export)
            cible = dest / relatif
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, cible)
            manifest["fichiers"][relatif.as_posix()] = _sha256(cible)
        except Exception as e:
            print(f"[sauvegardes] copie ignorée {src.name} : {e}")
    source_images = racine_export / "assets" / "tickets"
    if source_images.is_dir() and not _is_link(source_images):
        destination_images = dest / "assets" / "tickets"
        prefixe = f"{int(guild_id)}_"
        try:
            for image in source_images.iterdir():
                if (image.is_file() and not _is_link(image)
                        and image.name.startswith(prefixe)):
                    destination_images.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(image, destination_images / image.name)
        except OSError as exc:
            print(f"[sauvegardes] images ticket ignorées : {exc}")
    if not manifest["fichiers"]:
        shutil.rmtree(dest, ignore_errors=True)
        raise RuntimeError("aucun fichier à sauvegarder")
    try:
        (dest / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        shutil.rmtree(dest, ignore_errors=True)
        raise RuntimeError(f"manifest impossible : {e}")
    _purger(guild_id)
    return dest.name, len(manifest["fichiers"])


def verifier(nom: str, guild_id: int) -> tuple:
    if not isinstance(nom, str) or not NOM_RE.fullmatch(nom):
        return False, ["Nom invalide."]
    racine = dossier_serveur(guild_id).resolve()
    dossier = racine / nom
    if _is_link(dossier) or not dossier.is_dir() or dossier.resolve().parent != racine:
        return False, ["Dossier de sauvegarde invalide."]
    manifest_path = dossier / "manifest.json"
    if (_is_link(manifest_path) or not manifest_path.is_file()
            or manifest_path.resolve().parent != dossier.resolve()):
        return False, ["Manifest invalide."]
    try:
        if manifest_path.stat().st_size > 2 * 1024 * 1024:
            return False, ["Manifest trop volumineux."]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as e:
        return False, [f"Manifest illisible : {e}"]
    fichiers = manifest.get("fichiers") if isinstance(manifest, dict) else None
    if not isinstance(fichiers, dict) or not fichiers or len(fichiers) > 10000:
        return False, ["Liste de fichiers du manifest invalide."]
    lignes, ok = [], True
    for nom_f, attendu in fichiers.items():
        if not isinstance(nom_f, str) or not isinstance(attendu, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", attendu):
            ok = False
            lignes.append("• Entrée du manifest invalide.")
            continue
        relatif = Path(nom_f)
        if not _relative_backup_valide(relatif):
            ok = False
            lignes.append(f"• {nom_f} : chemin refusé")
            continue
        cible = dossier / relatif
        try:
            cible_resolue = cible.resolve()
        except (OSError, RuntimeError):
            cible_resolue = Path()
        if (_is_link(cible) or _is_link(cible.parent) or not cible.is_file()
                or cible.parent.resolve() != dossier.resolve() / relatif.parts[0]
                or dossier.resolve() not in cible_resolue.parents):
            ok = False
            lignes.append(f"• {nom_f} : absent ou chemin refusé")
            continue
        try:
            if cible.stat().st_size > MAX_BACKUP_FILE_BYTES:
                raise ValueError("fichier trop volumineux")
            reel = _sha256(cible)
            json.loads(cible.read_text(encoding="utf-8"))
        except Exception as e:
            ok = False
            lignes.append(f"• {nom_f} : illisible ({e})")
            continue
        if reel != attendu:
            ok = False
            lignes.append(f"• {nom_f} : MODIFIÉ depuis la sauvegarde")
        else:
            lignes.append(f"• {nom_f} : OK")
    if not lignes:
        return False, ["Sauvegarde vide."]
    return ok, lignes


def restaurer(nom: str, guild_id: int | None = None,
              owner_mybot: bool = False) -> dict:
    if not isinstance(nom, str) or not NOM_RE.fullmatch(nom):
        raise ValueError("Nom invalide.")
    if guild_id is None:
        raise ValueError("Un identifiant de serveur est obligatoire.")
    dossier_base = dossier_serveur(guild_id)
    dossier = dossier_base / nom
    if (_is_link(dossier) or not dossier.is_dir()
            or dossier.resolve().parent != dossier_base.resolve()):
        raise FileNotFoundError("Sauvegarde introuvable.")
    manifest_path = dossier / "manifest.json"
    if (_is_link(manifest_path) or not manifest_path.is_file()
            or manifest_path.resolve().parent != dossier.resolve()
            or manifest_path.stat().st_size > 2 * 1024 * 1024):
        raise RuntimeError("Manifest invalide.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as e:
        raise RuntimeError(f"manifest illisible : {e}")
    if not isinstance(manifest, dict) or not isinstance(manifest.get("fichiers"), dict):
        raise RuntimeError("Manifest invalide.")
    gid = manifest.get("gid")
    if gid is not None:
        if guild_id is None or int(gid) != int(guild_id):
            raise PermissionError(
                "sauvegarde créée par un autre serveur : restauration refusée.")
    elif not owner_mybot:
        raise PermissionError(
            "sauvegarde ancienne (sans serveur d'origine au manifest) : "
            "owners MonBot uniquement.")
    ok, _lignes = verifier(nom, guild_id)
    if not ok:
        raise RuntimeError("Sauvegarde corrompue : restauration refusée.")
    try:
        secu, _n = creer(guild_id)
    except Exception as e:
        raise RuntimeError(f"snapshot de sécurité impossible : {e}")
    rapport = {"securite": secu, "restaures": [], "echecs": []}
    racine = BACKUP_ROOT / str(int(guild_id))
    racine.mkdir(parents=True, exist_ok=True)
    a_importer = {}
    correspondances = {}
    for nom_f in manifest["fichiers"]:
        if not isinstance(nom_f, str):
            rapport["echecs"].append("entrée du manifest invalide")
            continue
        relatif = Path(nom_f)
        if not _relative_backup_valide(relatif):
            rapport["echecs"].append(f"{nom_f} (chemin refusé)")
            continue
        try:
            cible = (racine / relatif).resolve()
            if racine not in cible.parents:
                raise ValueError("chemin hors de la base serveur")
            cible_brute = racine / relatif
            if _is_link(cible_brute) or _is_link(cible_brute.parent):
                raise ValueError("destination de restauration symbolique")
            if cible_brute.parent.resolve() != (racine / relatif.parts[0]).resolve():
                raise ValueError("dossier destination invalide")
            source = dossier / relatif
            if (_is_link(source) or _is_link(source.parent) or not source.is_file()
                    or source.parent.resolve() != dossier.resolve() / relatif.parts[0]
                    or dossier.resolve() not in source.resolve().parents):
                raise ValueError("source de sauvegarde invalide")
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, cible)
            donnees = json.loads(cible.read_text(encoding="utf-8"))
            a_importer[relatif.name] = {str(int(guild_id)): donnees}
            correspondances[relatif.name] = nom_f
        except Exception as e:
            rapport["echecs"].append(f"{nom_f} ({e})")
    if a_importer:
        if server_store.save_datasets(a_importer, guilds={str(int(guild_id))}):
            rapport["restaures"].extend(correspondances[name] for name in a_importer)
        else:
            rapport["echecs"].append("import server_store : écriture groupée refusée")
    try:
        dossier_images = dossier / "assets" / "tickets"
        if dossier_images.is_dir():
            destination_images = asset_path("tickets")
            destination_images.mkdir(parents=True, exist_ok=True)
            prefixe = f"{int(guild_id)}_"
            for image in dossier_images.iterdir():
                if (image.is_file() and not _is_link(image)
                        and image.name.startswith(prefixe)):
                    shutil.copy2(image, destination_images / image.name)
    except Exception as e:
        rapport["echecs"].append(f"images ticket ({e})")
    try:
        restore_server_database(guild_id)
    except Exception as e:
        rapport["echecs"].append(f"rechargement de la base ({e})")
    try:
        rapport["recharges"] = len(storage.recharger_en_place())
    except Exception as e:
        rapport["echecs"].append(f"rechargement mémoire ({e})")
    return rapport


def _autorise(interaction) -> bool:
    try:
        from cogs.permissions import _peut_administrer, get_conf
        return bool(_peut_administrer(interaction.user, get_conf(interaction.guild.id)))
    except Exception:
        return False


class SauvegardesMainView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild

    def build_embed(self):
        noms = lister(self.guild.id)
        lignes = []
        for nom in noms[:10]:
            try:
                mf = json.loads((dossier_serveur(self.guild.id) / nom / "manifest.json").read_text(encoding="utf-8"))
                date = time.strftime("%d/%m/%Y %H:%M", time.gmtime(mf.get("date", 0)))
                lignes.append(f"• `{nom}` — {date} ({len(mf.get('fichiers', {}))} fichiers)")
            except Exception:
                lignes.append(f"• `{nom}` — (illisible)")
        return ui.embed("Sauvegardes des données",
                        "\n".join(lignes) if lignes else "*Aucune sauvegarde n’est enregistrée pour ce serveur.*",
                        sous_titre="Données MonBot (jamais de token)")

    @discord.ui.button(label="Créer", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def creer_btn(self, interaction, button):
        if not _autorise(interaction):
            await interaction.response.send_message("Cette action est réservée à l’équipe MonBot.", ephemeral=True)
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        try:
            nom, n = creer(self.guild.id)
        except Exception as e:
            traceback.print_exc()
            await interaction.followup.send(f"Échec : `{e}`", ephemeral=True)
            return
        try:
            from core import smartlog
            smartlog.noter(self.guild.id, "backup", interaction.user.id,
                           "sauvegarde créée", "ok", f"{nom} ({n} fichiers)")
        except Exception:
            pass
        await interaction.followup.send(
            content=f"Sauvegarde **`{nom}`** créée ({n} fichiers).",
            embed=self.build_embed(), view=self, ephemeral=True)

    @discord.ui.button(label="Vérifier", emoji=ui.icone("doc"), style=discord.ButtonStyle.gray, row=0)
    async def verifier_btn(self, interaction, button):
        if not _autorise(interaction):
            await interaction.response.send_message("Cette action est réservée à l’équipe MonBot.", ephemeral=True)
            return
        noms = lister(self.guild.id)
        if not noms:
            await interaction.response.send_message("Aucune sauvegarde n’est enregistrée pour ce serveur.", ephemeral=True)
            return
        v = VerifierView(self.guild)
        await interaction.response.edit_message(
            embed=ui.embed("Vérifier une sauvegarde", "Choisis une sauvegarde (lecture seule).",
                           sous_titre="Intégrité SHA256 + JSON"),
            view=v)

    @discord.ui.button(label="Restaurer", emoji=ui.icone("check"), style=discord.ButtonStyle.red, row=0)
    async def restaurer_btn(self, interaction, button):
        if not _autorise(interaction):
            await interaction.response.send_message("Cette action est réservée à l’équipe MonBot.", ephemeral=True)
            return
        noms = lister(self.guild.id)
        if not noms:
            await interaction.response.send_message("Aucune sauvegarde n’est enregistrée pour ce serveur.", ephemeral=True)
            return
        v = RestaurerView(self.guild)
        await interaction.response.edit_message(
            embed=ui.embed("Restaurer", "Choisis une sauvegarde à restaurer.",
                           sous_titre="Snapshot de sécurité d'abord"),
            view=v)

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        try:
            from cogs.permissions import OwnerMainView
            v = OwnerMainView(self.guild)
            await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)
        except Exception:
            await interaction.response.edit_message(content="Fermé.", view=None)


class _BackupSelect(discord.ui.Select):
    def __init__(self, guild: discord.Guild, action: str):
        self.guild = guild
        self.action = action
        opts = [discord.SelectOption(label=n, value=n) for n in lister(guild.id)[:25]]
        super().__init__(placeholder="Choisir une sauvegarde...",
                         options=opts or [discord.SelectOption(label="Aucune", value="aucune")],
                         min_values=1, max_values=1, row=0, disabled=not opts)

    async def callback(self, interaction: discord.Interaction):
        if not _autorise(interaction):
            await interaction.response.send_message("Cette action est réservée à l’équipe MonBot.", ephemeral=True)
            return
        if self.values[0] == "aucune":
            await interaction.response.defer(ephemeral=True)
            return
        if self.action == "verifier":
            ok, lignes = verifier(self.values[0], self.guild.id)
            await interaction.response.edit_message(
                embed=ui.embed(f"Intégrité — {self.values[0]}",
                               ("✅ **Saine**\n\n" if ok else "❌ **Problème**\n\n") + "\n".join(lignes)[:4000],
                               sous_titre="Vérification"),
                view=self.view)
        else:
            await interaction.response.edit_message(
                embed=ui.embed("Confirmer la restauration",
                               f"Sauvegarde : `{self.values[0]}`\n\n"
                               "• Un snapshot de sécurité est créé d'abord.\n"
                               "• Seuls les fichiers de la sauvegarde sont réécrits.\n"
                               "• Redémarre le bot après pour tout recharger.\n\n"
                               "Confirmer ?",
                               sous_titre="⚠️ Action risquée"),
                view=RestaurerConfirmView(self.view.guild, self.values[0]))


class VerifierView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(_BackupSelect(guild, "verifier"))

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = SauvegardesMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class RestaurerView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(_BackupSelect(guild, "restaurer"))

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = SauvegardesMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class RestaurerConfirmView(discord.ui.View):
    def __init__(self, guild: discord.Guild, nom: str):
        super().__init__(timeout=120)
        self.guild = guild
        self.nom = nom

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction, button):
        try:
            from cogs.permissions import get_conf, est_owner_mybot, actions_de
            conf = get_conf(self.guild.id)
            is_owner = interaction.user.id == self.guild.owner_id
            owner_mb = est_owner_mybot(conf, interaction.user.id)
            if not (is_owner or (owner_mb
                                 and "owner.reset" in actions_de(conf, interaction.user.id))):
                await interaction.response.send_message("Propriétaire (ou owner autorisé) uniquement.", ephemeral=True)
                return
        except Exception:
            await interaction.response.send_message("Vérification impossible.", ephemeral=True)
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        try:
            rapport = restaurer(self.nom, self.guild.id, owner_mb)
        except Exception as e:
            traceback.print_exc()
            await interaction.followup.send(f"Restauration refusée : `{e}`", ephemeral=True)
            return
        try:
            from core import smartlog
            smartlog.noter(self.guild.id, "backup", interaction.user.id,
                           "restauration", "ok" if not rapport["echecs"] else "partielle",
                           f"{self.nom} (+sécurité {rapport['securite']})")
        except Exception:
            pass
        lignes = [f"• {f}" for f in rapport["restaures"][:15]]
        if rapport["echecs"]:
            lignes.append("**Échecs :**")
            lignes += [f"• {e}" for e in rapport["echecs"][:10]]
        await interaction.followup.send(
            content=(f"Restauré depuis **`{self.nom}`** "
                     f"(sécurité : `{rapport['securite']}`). **Redémarre le bot.**"),
            embed=ui.embed("Restauration terminée", "\n".join(lignes)[:4000] or "*rien*",
                           sous_titre="Données MonBot"),
            ephemeral=True)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        v = SauvegardesMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class SauvegardesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="resetsave", description="Effacer toutes les données MonBot de ce serveur")
    @app_commands.guild_only()
    async def reset_server_save(self, interaction: discord.Interaction):
        if interaction.guild is None or interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message(
                "⛔ Cette commande est réservée au propriétaire du serveur 👑.",
                ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            from cogs.confidentialite import purger_serveur
            purger_serveur(interaction.guild.id)
            from core import server_store
            if str(interaction.guild.id) in server_store.list_guilds():
                raise RuntimeError("La base de données du serveur n'a pas pu être effacée.")
        except Exception as exc:
            traceback.print_exc()
            await interaction.followup.send(
                f"⚠️ La réinitialisation a rencontré une erreur : `{type(exc).__name__}`.",
                ephemeral=True)
            return

        await interaction.followup.send(
            f"✅ Base de données et données actives de **{interaction.guild.name}** réinitialisées.",
            ephemeral=True)


async def setup(bot):
    await bot.add_cog(SauvegardesCog(bot))

