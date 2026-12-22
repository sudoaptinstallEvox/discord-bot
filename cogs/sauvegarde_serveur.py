## By j6hf - sauvegarde_serveur.py
## Pas de betises avec mon bot

import traceback
from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.erreurs import gerer_erreur_permission, signaler_erreur
from core.instantane_sauvegarde import creer_snapshot, resume_snapshot
from core.restauration_sauvegardes import (
    OPTIONS,
    permissions_manquantes,
    restauration_en_cours,
    restaurer,
)
from core.stockage_sauvegardes import (
    BackupEnDouble,
    LimiteBackupsAtteinte,
    NOM_MAX,
    backup_appartient_a,
    backup_existe_ailleurs,
    creer_backup,
    limite_backups,
    lister_backups,
    lister_backups_createur,
    lister_backups_utilisateur,
    nombre_backups_utilisateur,
    obtenir_backup,
    renommer_backup,
    supprimer_backup,
    trouver_backup,
)
from core.erreurs import message_erreur

COULEUR = ui.VIOLET


def est_admin(interaction: discord.Interaction) -> bool:
    membre = interaction.user
    return isinstance(membre, discord.Member) and membre.guild_permissions.administrator


def est_proprietaire(interaction: discord.Interaction) -> bool:
    return interaction.guild is not None and interaction.user.id == interaction.guild.owner_id


def faire_embed(titre: str, description: str = "", couleur=COULEUR) -> discord.Embed:
    return ui.embed(titre, description, couleur=couleur)


def _dernier_dimanche_utc(annee: int, mois: int) -> datetime:
    base = datetime(annee, mois, 31)
    return datetime(annee, mois, 31, 1, tzinfo=timezone.utc) - timedelta(
        days=(base.weekday() + 1) % 7
    )


def date_paris(timestamp) -> str:
    try:
        dt = datetime.fromtimestamp(float(timestamp), timezone.utc)
    except Exception:
        dt = datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        dt = dt.astimezone(ZoneInfo("Europe/Paris"))
    except Exception:
        debut = _dernier_dimanche_utc(dt.year, 3)
        fin = _dernier_dimanche_utc(dt.year, 10)
        dt = dt + timedelta(hours=2 if debut <= dt < fin else 1)
    return dt.strftime("%d/%m/%Y à %H:%M")


def resume_texte(data: dict) -> str:
    resume = resume_snapshot(data)
    lignes = [
        f"• **Rôles :** {resume['roles']}",
        f"• **Catégories :** {resume['categories']}",
        f"• **Salons :** {resume['salons']}",
        f"• **Permissions :** {resume['overwrites']}",
        f"• **Émojis :** {resume['emojis']}",
        f"• **Stickers :** {resume['stickers']}",
        f"• **Effets sonores :** {resume['soundboard']}",
    ]
    return "\n".join(lignes)


def options_chargement(data: dict) -> dict:
    return {
        "roles": True,
        "role_permissions": True,
        "categories": True,
        "channels": True,
        "channel_permissions": True,
        "emojis": True,
        "stickers": True,
        "soundboard": True,
        "icon": True,
        "delete_channels": True,
        "delete_roles": True,
        "delete_emojis": True,
        "delete_stickers": True,
        "delete_soundboard": True,
    }


def resoudre(interaction: discord.Interaction, id_texte: str, tout_serveur: bool = False):
    if tout_serveur:
        backup = trouver_backup(id_texte)
    else:
        backup = obtenir_backup(interaction.guild_id, id_texte)
    if backup is not None:
        return backup, None
    if backup_existe_ailleurs(interaction.guild_id, id_texte):
        return None, faire_embed(
            "Accès refusé",
            "Cette sauvegarde n'appartient pas à ce serveur.",
            ui.ERREUR,
        )
    return None, faire_embed(
        "Sauvegarde introuvable",
        "Aucune sauvegarde avec cet identifiant sur ce serveur.\nUtilise `/backup lister` pour voir tes sauvegardes.",
        ui.ERREUR,
    )


def resoudre_personnel(interaction: discord.Interaction, id_texte: str):
    backup, erreur = resoudre(interaction, id_texte)
    if erreur is not None:
        return None, erreur
    if not backup_appartient_a(backup, interaction.user.id):
        return None, faire_embed(
            "Accès refusé",
            "Cette sauvegarde ne t'appartient pas.",
            ui.ERREUR,
        )
    return backup, None


def embed_limite(limite: int) -> discord.Embed:
    return faire_embed(
        "Limite atteinte",
        f"Impossible, votre limite de backup est atteinte ({limite}), "
        "supprimez-en une, ou passez en abonnement premium.",
        ui.ERREUR,
    )


def embed_aucune_sauvegarde() -> discord.Embed:
    return faire_embed(
        "Aucune sauvegarde",
        "Tu ne possèdes aucune sauvegarde sur ce serveur.\n\nUtilise `/backup creer` pour en créer une.",
    )


async def afficher(interaction: discord.Interaction, embed: discord.Embed, view=None):
    if interaction.type == discord.InteractionType.component:
        await interaction.response.edit_message(embed=embed, view=view)
    else:
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


class BackupView(discord.ui.View):
    def __init__(self, interaction: discord.Interaction, timeout: float = 300):
        super().__init__(timeout=timeout)
        self.auteur_id = interaction.user.id
        self.guild_id = interaction.guild_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.guild_id != self.guild_id or interaction.user.id != self.auteur_id:
            await interaction.response.send_message(
                "❌ Ce menu ne t'appartient pas.",
                ephemeral=True,
            )
            return False
        if not est_admin(interaction):
            await interaction.response.send_message(
                "❌ Tu dois avoir la permission Administrateur pour utiliser ce menu.",
                ephemeral=True,
            )
            return False
        return True


class ProprietaireView(BackupView):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not await super().interaction_check(interaction):
            return False
        if not est_proprietaire(interaction):
            await interaction.response.send_message(
                "👑 Seul le propriétaire du serveur peut charger une sauvegarde.",
                ephemeral=True,
            )
            return False
        return True


class FermerView(BackupView):
    @discord.ui.button(label="Fermer", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def fermer(self, interaction: discord.Interaction, button):
        try:
            await interaction.response.defer()
            await interaction.delete_original_response()
        except Exception:
            pass


class ChoixSelect(discord.ui.Select):
    def __init__(self, backups: list, placeholder: str):
        options = [
            discord.SelectOption(
                label=str(b["backup_name"])[:100],
                value=str(b["backup_id"]),
                description=date_paris(b.get("created_at", 0))[:100],
                emoji="📦",
            )
            for b in backups[:25]
        ]
        super().__init__(
            placeholder=placeholder,
            options=options,
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        backup, erreur = resoudre(interaction, self.values[0])
        if erreur is not None:
            await interaction.response.edit_message(embed=erreur, view=None)
            return
        await self.view.lancer(interaction, backup)


class ChoixBackupView(BackupView):
    def __init__(self, interaction, backups, placeholder, action):
        super().__init__(interaction)
        self.callback_action = action
        self.add_item(ChoixSelect(backups, placeholder))

    async def lancer(self, interaction, backup):
        await self.callback_action(interaction, backup)


def embed_resultat(backup_id: str, nom: str, rapport) -> discord.Embed:
    if rapport is None:
        return faire_embed(
            "Le chargement a rencontré une erreur.",
            "Certaines opérations n'ont pas pu être effectuées. Vérifie l'état du serveur avant de réessayer.",
            ui.ERREUR,
        )
    masquees = {
        "delete_channels", "delete_roles", "delete_emojis",
        "delete_stickers", "delete_soundboard",
    }
    restaures = "\n".join(
        f"🟢 {libelle}"
        for cle, libelle, _ in OPTIONS
        if cle in rapport.options_restaurees and cle not in masquees
    ) or "*Aucun*"
    if rapport.ok:
        embed = faire_embed(
            "Sauvegarde chargée",
            f"La sauvegarde `{backup_id}` a été chargée sur le serveur.\n\n"
            f"**Éléments restaurés :**\n{restaures}",
            ui.SUCCES,
        )
    else:
        embed = faire_embed(
            "Chargement partiel",
            "Certaines opérations n'ont pas pu être effectuées.\n\n"
            f"**Éléments restaurés sans erreur :**\n{restaures}",
            ui.ERREUR,
        )
        embed.add_field(
            name=ui.champ("Détail"),
            value="\n".join(f"• {message[:150]}" for message in rapport.erreurs[:5])[:1000],
            inline=False,
        )
    if rapport.stats:
        embed.add_field(
            name=ui.champ("Résumé"),
            value="\n".join(f"• {cle} : {valeur}" for cle, valeur in rapport.stats.items())[:1000],
            inline=False,
        )
    if rapport.avertissements:
        uniques = list(dict.fromkeys(rapport.avertissements))[:5]
        embed.add_field(
            name=ui.champ("À noter"),
            value="\n".join(f"• {message}" for message in uniques)[:1000],
            inline=False,
        )
    return embed


class ChargementConfirmationView(ProprietaireView):
    def __init__(self, interaction, backup: dict):
        super().__init__(interaction, timeout=180)
        self.backup_id = backup["backup_id"]
        self.nom = backup["backup_name"]
        self.created_at = backup.get("created_at", 0)
        self.data = backup.get("backup_data") or {}
        self.options = options_chargement(self.data)

    def build_embed(self) -> discord.Embed:
        description = (
            "⚠️ **Tout le contenu actuel du serveur va être supprimé.**\n"
            "Les catégories, salons, rôles, émojis, stickers et effets sonores vont d'abord être vidés, puis remplacés par ceux de la sauvegarde. La photo de profil du serveur sera aussi restaurée. Cette action est irréversible.\n\n"
            f"📦 **Sauvegarde :** {self.nom}\n"
            f"🆔 `{self.backup_id}`\n"
            f"📅 **Créée le :** {date_paris(self.created_at)}\n\n"
            f"**Contenu de la sauvegarde :**\n{resume_texte(self.data)}"
        )
        return faire_embed("Charger cette sauvegarde ?", description, ui.ERREUR)

    @discord.ui.button(
        label="Charger la backup",
        emoji=ui.icone("check"),
        style=discord.ButtonStyle.danger,
        row=0,
    )
    async def charger(self, interaction: discord.Interaction, button):
        if not est_proprietaire(interaction):
            await interaction.response.send_message(
                "👑 Seul le propriétaire du serveur peut charger une sauvegarde.",
                ephemeral=True,
            )
            return
        backup = trouver_backup(self.backup_id)
        if backup is None:
            await interaction.response.edit_message(
                embed=faire_embed(
                    "Sauvegarde introuvable",
                    "Cette sauvegarde a été supprimée entre-temps.",
                    ui.ERREUR,
                ),
                view=None,
            )
            return
        if restauration_en_cours(interaction.guild_id):
            await interaction.response.send_message(
                "⏳ Un chargement est déjà en cours sur ce serveur.",
                ephemeral=True,
            )
            return
        manquantes = permissions_manquantes(interaction.guild, self.options)
        if manquantes:
            await interaction.response.send_message(
                "❌ Il me manque des permissions pour charger la sauvegarde :\n• "
                + "\n• ".join(manquantes),
                ephemeral=True,
            )
            return
        debut = f"📦 **Sauvegarde :** {self.nom}\n🆔 `{self.backup_id}`\n\nVeuillez patienter..."
        await interaction.response.edit_message(
            embed=faire_embed("Chargement en cours...", debut),
            view=None,
        )

        async def progression(texte: str):
            try:
                await interaction.edit_original_response(
                    embed=faire_embed("Chargement en cours...", f"{debut}\n\n⏳ {texte}")
                )
            except Exception:
                pass

        try:
            rapport = await restaurer(
                interaction.guild,
                backup["backup_data"],
                self.options,
                progression,
            )
        except Exception:
            traceback.print_exc()
            rapport = None
        resultat = embed_resultat(self.backup_id, self.nom, rapport)
        try:
            from core import smartlog
            smartlog.noter(
                interaction.guild_id,
                "backup",
                interaction.user.id,
                f"chargement {self.backup_id}",
                "ok" if rapport and rapport.ok else "échec",
            )
        except Exception:
            pass
        try:
            await interaction.edit_original_response(embed=resultat)
        except Exception:
            try:
                await interaction.user.send(embed=resultat)
            except Exception:
                pass

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=0)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=faire_embed("Chargement annulé.", "Rien n'a été modifié."),
            view=None,
        )


class SuppressionConfirmationView(BackupView):
    def __init__(self, interaction, backup: dict):
        super().__init__(interaction, timeout=120)
        self.backup_id = backup["backup_id"]
        self.nom = backup["backup_name"]
        self.created_at = backup.get("created_at", 0)

    def build_embed(self) -> discord.Embed:
        return faire_embed(
            "Supprimer cette sauvegarde ?",
            f"📦 **{self.nom}**\n🆔 `{self.backup_id}`\n📅 {date_paris(self.created_at)}\n\n"
            "⚠️ **Cette action est irréversible.**\n"
            "La sauvegarde sera définitivement supprimée et ne pourra pas être récupérée.",
            ui.AVERTISSEMENT,
        )

    @discord.ui.button(label="Supprimer", emoji=ui.icone("trash"), style=discord.ButtonStyle.danger)
    async def supprimer(self, interaction: discord.Interaction, button):
        if supprimer_backup(self.guild_id, self.backup_id):
            try:
                from core import smartlog
                smartlog.noter(
                    self.guild_id,
                    "backup",
                    interaction.user.id,
                    f"sauvegarde supprimée {self.backup_id}",
                    "ok",
                )
            except Exception:
                pass
            embed = faire_embed(
                "Sauvegarde supprimée",
                f"La sauvegarde `{self.backup_id}` a été supprimée définitivement.",
                ui.SUCCES,
            )
        else:
            embed = faire_embed(
                "Sauvegarde introuvable",
                "Cette sauvegarde a déjà été supprimée.",
                ui.ERREUR,
            )
        await interaction.response.edit_message(embed=embed, view=None)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=faire_embed(
                "Suppression annulée.",
                "La sauvegarde n'a pas été supprimée.",
            ),
            view=None,
        )


async def ouvrir_confirmation_chargement(interaction: discord.Interaction, backup: dict):
    vue = ChargementConfirmationView(interaction, backup)
    await afficher(interaction, vue.build_embed(), vue)


async def ouvrir_confirmation_suppression(interaction: discord.Interaction, backup: dict):
    vue = SuppressionConfirmationView(interaction, backup)
    await afficher(interaction, vue.build_embed(), vue)


class BackupCog(commands.Cog):
    backup = app_commands.Group(
        name="backup",
        description="Sauvegardes du serveur",
        guild_only=True,
        default_permissions=discord.Permissions(administrator=True),
    )

    def __init__(self, bot):
        self.bot = bot

    @backup.command(name="creer", description="Créer une sauvegarde complète du serveur")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(nom="Nom de la sauvegarde (optionnel)")
    async def creer(
        self,
        interaction: discord.Interaction,
        nom: Optional[app_commands.Range[str, 1, NOM_MAX]] = None,
    ):
        if not est_admin(interaction):
            await interaction.response.send_message(
                embed=faire_embed("Accès refusé", "Permission Administrateur requise.", ui.ERREUR),
                ephemeral=True,
            )
            return
        limite = limite_backups(interaction.user.id)
        if nombre_backups_utilisateur(interaction.user.id) >= limite:
            await interaction.response.send_message(
                embed=embed_limite(limite),
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)

        async def progression(idx, total, etape, traites, total_items):
            try:
                await interaction.edit_original_response(
                    embed=faire_embed(
                        "Sauvegarde en cours...",
                        f"**Étape {idx}/{total} :** {etape}\n"
                        f"**Éléments traités :** {traites}/{total_items}",
                    )
                )
            except Exception:
                pass

        try:
            data, ignores = await creer_snapshot(interaction.guild, progression)
            meta = creer_backup(
                interaction.guild_id,
                nom or "",
                interaction.user.id,
                data,
                interaction.guild.name,
            )
        except LimiteBackupsAtteinte as exc:
            await interaction.edit_original_response(embed=embed_limite(exc.limite))
            return
        except BackupEnDouble:
            await interaction.edit_original_response(
                embed=faire_embed(
                    "Doublon détecté",
                    "Cette sauvegarde est identique à une sauvegarde que tu possèdes déjà. "
                    "Supprime l'ancienne ou modifie le serveur avant d'en créer une nouvelle.",
                    ui.ERREUR,
                )
            )
            return
        except Exception as e:
            traceback.print_exc()
            await interaction.edit_original_response(
                embed=faire_embed(
                    "Erreur",
                    f"La sauvegarde n'a pas pu être créée : `{message_erreur(e)}`",
                    ui.ERREUR,
                )
            )
            return
        detail = resume_texte(data)
        if ignores:
            detail += f"\n\n⚠️ {ignores} salon(s) non géré(s) ignoré(s)."
        embed = faire_embed(
            "Sauvegarde créée",
            "La sauvegarde du serveur a été créée avec succès.\n\n"
            f"🆔 **ID :**\n`{meta['backup_id']}`\n\n"
            f"📅 **Créée le :**\n{date_paris(meta['created_at'])}\n\n"
            f"**Contenu sauvegardé :**\n{detail}",
            ui.SUCCES,
        )
        await interaction.edit_original_response(embed=embed, view=FermerView(interaction))
        try:
            from core import smartlog
            smartlog.noter(
                interaction.guild_id,
                "backup",
                interaction.user.id,
                f"sauvegarde créée {meta['backup_id']}",
                "ok",
                meta.get("backup_name", ""),
            )
        except Exception:
            pass

    @backup.command(name="lister", description="Lister les sauvegardes de ce serveur")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def lister(self, interaction: discord.Interaction):
        if not est_admin(interaction):
            await interaction.response.send_message(
                embed=faire_embed("Accès refusé", "Permission Administrateur requise.", ui.ERREUR),
                ephemeral=True,
            )
            return
        backups = lister_backups_createur(interaction.guild_id, interaction.user.id)
        limite = limite_backups(interaction.user.id)
        if not backups:
            await interaction.response.send_message(
                embed=embed_aucune_sauvegarde(),
                ephemeral=True,
            )
            return
        lignes = [
            f"📦 **{b['backup_name']}**\n"
            f"🆔 `{b['backup_id']}`\n"
            f"📅 {date_paris(b.get('created_at', 0))}"
            for b in backups
        ]
        embed = faire_embed(
            "Mes sauvegardes",
            "\n\n".join(lignes)[:4000],
        )
        embed.set_footer(
            text=f"{len(backups)}/{limite} sauvegarde(s) • /backup charger [id] • /backup supprimer [id]"
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @backup.command(name="charger", description="Charger une sauvegarde sur le serveur")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(id="ID de la sauvegarde (propositions automatiques)")
    async def charger(self, interaction: discord.Interaction, id: Optional[str] = None):
        if not est_admin(interaction):
            await interaction.response.send_message(
                embed=faire_embed("Accès refusé", "Permission Administrateur requise.", ui.ERREUR),
                ephemeral=True,
            )
            return
        if not est_proprietaire(interaction):
            await interaction.response.send_message(
                embed=faire_embed(
                    "Accès refusé",
                    "👑 Seul le propriétaire du serveur peut charger une sauvegarde.",
                    ui.ERREUR,
                ),
                ephemeral=True,
            )
            return
        if id:
            backup, erreur = resoudre(interaction, id, tout_serveur=True)
            if erreur is not None:
                await interaction.response.send_message(embed=erreur, ephemeral=True)
                return
            await ouvrir_confirmation_chargement(interaction, backup)
            return
        backups = lister_backups(interaction.guild_id)
        if not backups:
            await interaction.response.send_message(
                embed=embed_aucune_sauvegarde(),
                ephemeral=True,
            )
            return
        vue = ChoixBackupView(
            interaction,
            backups,
            "Choisis la sauvegarde à charger…",
            ouvrir_confirmation_chargement,
        )
        await interaction.response.send_message(
            embed=faire_embed(
                "Chargement d'une sauvegarde",
                "Sélectionne la sauvegarde à charger :",
            ),
            view=vue,
            ephemeral=True,
        )

    @backup.command(name="renommer", description="Renommer une sauvegarde")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(id="ID de la sauvegarde", nom="Nouveau nom")
    async def renommer(
        self,
        interaction: discord.Interaction,
        id: str,
        nom: app_commands.Range[str, 1, NOM_MAX],
    ):
        if not est_admin(interaction):
            await interaction.response.send_message(
                embed=faire_embed("Accès refusé", "Permission Administrateur requise.", ui.ERREUR),
                ephemeral=True,
            )
            return
        backup, erreur = resoudre_personnel(interaction, id)
        if erreur is not None:
            await interaction.response.send_message(embed=erreur, ephemeral=True)
            return
        ancien = renommer_backup(interaction.guild_id, backup["backup_id"], nom)
        if ancien is None:
            await interaction.response.send_message(
                embed=faire_embed("Nom invalide", "Le nouveau nom est vide.", ui.ERREUR),
                ephemeral=True,
            )
            return
        nouveau = obtenir_backup(interaction.guild_id, backup["backup_id"])["backup_name"]
        await interaction.response.send_message(
            embed=faire_embed(
                "Sauvegarde renommée",
                f"**Ancien nom :**\n{ancien}\n\n**Nouveau nom :**\n{nouveau}\n\n"
                f"🆔 `{backup['backup_id']}`",
                ui.SUCCES,
            ),
            ephemeral=True,
        )

    @backup.command(name="supprimer", description="Supprimer une sauvegarde")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(id="ID de la sauvegarde (propositions automatiques)")
    async def supprimer(self, interaction: discord.Interaction, id: Optional[str] = None):
        if not est_admin(interaction):
            await interaction.response.send_message(
                embed=faire_embed("Accès refusé", "Permission Administrateur requise.", ui.ERREUR),
                ephemeral=True,
            )
            return
        if id:
            backup, erreur = resoudre_personnel(interaction, id)
            if erreur is not None:
                await interaction.response.send_message(embed=erreur, ephemeral=True)
                return
            await ouvrir_confirmation_suppression(interaction, backup)
            return
        backups = lister_backups_createur(interaction.guild_id, interaction.user.id)
        if not backups:
            await interaction.response.send_message(
                embed=embed_aucune_sauvegarde(),
                ephemeral=True,
            )
            return
        vue = ChoixBackupView(
            interaction,
            backups,
            "Choisis la sauvegarde à supprimer…",
            ouvrir_confirmation_suppression,
        )
        await interaction.response.send_message(
            embed=faire_embed(
                "Suppression d'une sauvegarde",
                "Sélectionne la sauvegarde à supprimer :",
            ),
            view=vue,
            ephemeral=True,
        )

    async def _autocompletion(self, interaction: discord.Interaction, current: str, tous: bool = False):
        try:
            if interaction.guild_id is None:
                return []
            backups = []
            vus = set()
            if tous:
                candidats = list(lister_backups(interaction.guild_id) or [])
                candidats += list(lister_backups_utilisateur(interaction.user.id) or [])
            else:
                candidats = list(lister_backups_createur(interaction.guild_id, interaction.user.id) or [])
            for backup in candidats:
                if not isinstance(backup, dict):
                    continue
                identifiant = str(backup.get("backup_id", ""))
                if not identifiant or identifiant in vus:
                    continue
                vus.add(identifiant)
                backups.append(backup)
            choix = []
            recherche = (current or "").strip().lower()
            for backup in backups:
                nom = str(backup.get("backup_name") or "Sans nom")
                identifiant = str(backup.get("backup_id") or "")
                texte = f"{nom} ({identifiant})"
                if recherche in identifiant.lower() or recherche in texte.lower():
                    choix.append(app_commands.Choice(name=texte[:100], value=identifiant))
                if len(choix) >= 25:
                    break
            return choix
        except Exception:
            traceback.print_exc()
            return []

    @charger.autocomplete("id")
    async def _ac_charger(self, interaction: discord.Interaction, current: str):
        return await self._autocompletion(interaction, current, tous=True)

    @renommer.autocomplete("id")
    async def _ac_renommer(self, interaction: discord.Interaction, current: str):
        return await self._autocompletion(interaction, current)

    @supprimer.autocomplete("id")
    async def _ac_supprimer(self, interaction: discord.Interaction, current: str):
        return await self._autocompletion(interaction, current)

    async def cog_app_command_error(self, interaction: discord.Interaction, error):
        if isinstance(error, app_commands.errors.MissingPermissions):
            await gerer_erreur_permission(interaction, error)
            return
        traceback.print_exception(type(error), error, error.__traceback__)
        await signaler_erreur(interaction, error, getattr(self, "bot", None))
        message = "❌ Une erreur est survenue. Consulte les logs du bot."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except Exception:
            pass


async def setup(bot):
    await bot.add_cog(BackupCog(bot))
