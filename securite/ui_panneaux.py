## By j6hf - ui_panneaux.py
## Pas de betises avec mon bot

import re
import time
import traceback

import discord

from core import ui
from securite import diagnostic, evenements, incidents, niveaux, stockage


CHANTIERS = [
    ("anti_raid", "Anti-Raid (tout le moteur)", "shield"),
    ("anti_webhook", "Anti-Webhook", "globe"),
    ("anti_bot", "Anti-Bot", "robot"),
    ("anti_lien", "Anti-Lien", "link"),
    ("anti_mention", "Anti-Mention", "scroll_text"),
]

NOM_CHANTIER = dict((c, n) for c, n, _i in CHANTIERS)

ACTIONS_MESSAGE = [
    ("supprimer", "Supprimer le message fautif"),
    ("mute", "Mute temporaire de l'auteur"),
]

ACTIONS_BOT = [
    ("expulser_bot", "Expulser le bot ajouté"),
    ("retirer_roles_ajouteur", "Retirer les rôles de l'ajouteur"),
    ("expulser_ajouteur", "Expulser l'ajouteur"),
    ("bannir_ajouteur", "Bannir l'ajouteur"),
]


def _bot_de(guild):
    try:
        return guild._state.client
    except Exception:
        return None


class BaseSecuriteView(discord.ui.View):
    timeout = 600

    def __init__(self, guild_id: int, user_id: int, guild=None):
        super().__init__(timeout=self.timeout)
        self.guild_id = int(guild_id)
        self.user_id = int(user_id)
        self.guild = guild
        self.message = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.guild_id != self.guild_id or interaction.user.id != self.user_id:
            await _repondre(interaction,
                            "Ce panneau ne correspond pas à ton serveur ou à ton compte.")
            return False
        try:
            from cogs.permissions import acces_panneau
            ok, raison = acces_panneau(interaction, "config.antiraid")
        except Exception:
            ok, raison = False, "Vérification des droits impossible. Accès refusé."
        if not ok:
            await _repondre(interaction, f"⛔ {raison}")
            return False
        return True

    async def on_error(self, interaction: discord.Interaction,
                       error: Exception, item) -> None:
        from core.erreurs import signaler_erreur
        traceback.print_exception(type(error), error, error.__traceback__)
        await signaler_erreur(interaction, error)
        await _repondre(interaction,
                        "Erreur du panneau — si ça persiste, signale-le "
                        "au staff.")

    def _reconstruire(self, gid: int, uid: int, guild=None):
        return type(self)(gid, uid, guild)

    async def _rafraichir(self, interaction: discord.Interaction) -> None:
        vue = self._reconstruire(self.guild_id, self.user_id,
                                 interaction.guild)
        await interaction.response.edit_message(
            embed=vue.build_embed(interaction.guild), view=vue)
        vue.message = interaction.message

    async def _naviguer(self, interaction: discord.Interaction, classe) -> None:
        vue = classe(self.guild_id, self.user_id, interaction.guild)
        await interaction.response.edit_message(
            embed=vue.build_embed(interaction.guild), view=vue)
        vue.message = interaction.message

    async def fermer(self, interaction: discord.Interaction):
        await interaction.response.edit_message(
            content="Menu de sécurité fermé.", embed=None, view=None)
        self.stop()


async def _repondre(interaction: discord.Interaction, texte: str) -> None:
    try:
        if interaction.response.is_done():
            await interaction.followup.send(texte, ephemeral=True)
        else:
            await interaction.response.send_message(texte, ephemeral=True)
    except Exception:
        pass


class BoutonRetour(discord.ui.Button):
    def __init__(self, classe, row: int = 4):
        super().__init__(label="Retour", emoji=ui.icone("arrow_left"),
                         style=ui.GRIS, row=row)
        self.classe = classe

    async def callback(self, interaction: discord.Interaction):
        await self.view._naviguer(interaction, self.classe)


class BoutonFermer(discord.ui.Button):
    def __init__(self, row: int = 4):
        super().__init__(label="Fermer", emoji=ui.icone("cross"),
                         style=ui.GRIS, row=row)

    async def callback(self, interaction: discord.Interaction):
        await self.view.fermer(interaction)


class BoutonActualiser(discord.ui.Button):
    def __init__(self, row: int = 4):
        super().__init__(label="Actualiser", emoji=ui.icone("clock"),
                         style=ui.GRIS, row=row)

    async def callback(self, interaction: discord.Interaction):
        await self.view._rafraichir(interaction)


class BoutonNav(discord.ui.Button):
    def __init__(self, label: str, icone: str, classe, row: int = 1):
        super().__init__(label=label, emoji=ui.icone(icone),
                         style=ui.GRIS, row=row)
        self.classe = classe

    async def callback(self, interaction: discord.Interaction):
        await self.view._naviguer(interaction, self.classe)


class BoutonInterrupteur(discord.ui.Button):
    def __init__(self, chemin: str, label: str, valeur: bool, row: int = 0):
        self.chemin = chemin
        self.valeur = bool(valeur)
        super().__init__(
            label=f"{label} : {'Activé' if self.valeur else 'Désactivé'}",
            emoji=ui.icone("check" if self.valeur else "cross"),
            style=ui.ACTIF if self.valeur else ui.GRIS, row=row)

    async def callback(self, interaction: discord.Interaction):
        stockage.set_param(self.view.guild_id, self.chemin,
                           not self.valeur)
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class BoutonModalInt(discord.ui.Button):
    def __init__(self, label: str, icone: str, modal_factory, row: int = 1):
        super().__init__(label=label, emoji=ui.icone(icone),
                         style=ui.GRIS, row=row)
        self.modal_factory = modal_factory

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(
            self.modal_factory(self.view))


class BoutonModalIds(discord.ui.Button):
    def __init__(self, label: str, icone: str, modal, row: int = 3):
        super().__init__(label=label, emoji=ui.icone(icone),
                         style=ui.GRIS, row=row)
        self.modal = modal

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(self.modal)


class ModalInt(discord.ui.Modal):
    def __init__(self, titre: str, chantier: str, champs: list,
                 guild_id: int, retour_builder):
        self.chantier = chantier
        self.guild_id = int(guild_id)
        self.retour_builder = retour_builder
        self.champs_def = champs
        self.widgets = []
        for label, chemin, defaut in champs:
            valeur = stockage.get_param(
                self.guild_id, f"{chantier}.{chemin}", defaut)
            try:
                valeur = int(valeur)
            except Exception:
                valeur = int(defaut)
            entree = discord.ui.TextInput(
                label=str(label)[:45], default=str(valeur),
                max_length=6, required=True)
            self.widgets.append(entree)
        super().__init__(title=titre[:45])
        for widget_entree in self.widgets:
            self.add_item(widget_entree)

    async def on_submit(self, interaction: discord.Interaction):
        valeurs = []
        for (_label, chemin, _), widget in zip(self.champs_def,
                                                self.widgets):
            try:
                val = int((widget.value or "").strip())
            except ValueError:
                await interaction.response.send_message(
                    f"Le seuil « {_label} » doit être un nombre entier.",
                    ephemeral=True)
                return
            valeurs.append((chemin, max(1, min(val, 100000))))

        for chemin, val in valeurs:
            stockage.set_param(self.guild_id, f"{self.chantier}.{chemin}",
                               val)
        stockage.flush_config()
        vue = self.retour_builder(self.guild_id, interaction.user.id,
                                  interaction.guild)
        await interaction.response.edit_message(
            embed=vue.build_embed(interaction.guild), view=vue)
        vue.message = interaction.message


class ModalIds(discord.ui.Modal):
    def __init__(self, titre: str, chemin: str, guild_id: int,
                 retour_builder, mode: str = "id"):
        self.chemin = chemin
        self.guild_id = int(guild_id)
        self.retour_builder = retour_builder
        self.mode = mode
        actuels = stockage.get_param(self.guild_id, chemin, []) or []
        self.entree = discord.ui.TextInput(
            label="Valeurs (une par ligne, ou séparées par « , »)",
            default=", ".join(str(x) for x in actuels[:30]),
            style=discord.TextStyle.paragraph,
            max_length=1000, required=False)
        super().__init__(title=titre[:45])
        self.add_item(self.entree)

    async def on_submit(self, interaction: discord.Interaction):
        brut = self.entree.value or ""
        if self.mode == "id":
            valeurs = [int(x) for x in re.findall(r"\d{5,25}", brut)]
            vues = []
            for v in valeurs:
                if v not in vues:
                    vues.append(v)
        else:
            vues = [m.strip().lower().lstrip(".") for m in
                    re.split(r"[,\n;]+", brut) if m.strip()]
        stockage.set_param(self.guild_id, self.chemin, vues)
        stockage.flush_config()
        vue = self.retour_builder(self.guild_id, interaction.user.id,
                                  interaction.guild)
        await interaction.response.edit_message(
            embed=vue.build_embed(interaction.guild), view=vue)
        vue.message = interaction.message


class ModalAjout(discord.ui.Modal):
    def __init__(self, titre: str, chemin: str, guild_id: int):
        self.chemin = chemin
        self.guild_id = int(guild_id)
        self.entree = discord.ui.TextInput(label="ID (mention acceptée)",
                                           max_length=40, required=True)
        super().__init__(title=titre[:45])
        self.add_item(self.entree)

    async def on_submit(self, interaction: discord.Interaction):
        brut = self.entree.value or ""
        m = re.search(r"\d{5,25}", brut)
        if m is None:
            await interaction.response.send_message(
                "⛔ ID invalide — entre un identifiant numérique.",
                ephemeral=True)
            return
        valeur = int(m.group(0))
        liste = list(stockage.get_param(self.guild_id, self.chemin, []) or [])
        if valeur not in liste:
            liste.append(valeur)
        stockage.set_param(self.guild_id, self.chemin, liste)
        stockage.flush_config()
        vue = ExemptionsView(self.guild_id, interaction.user.id,
                             interaction.guild)
        await interaction.response.edit_message(
            embed=vue.build_embed(interaction.guild), view=vue)
        vue.message = interaction.message


class AccueilView(BaseSecuriteView):
    def __init__(self, guild_id: int, user_id: int, guild=None):
        super().__init__(guild_id, user_id, guild)
        conf = stockage.config(guild_id)
        actif = bool(conf.get("actif"))
        niveau = int(conf.get("niveau", 2))

        for n in (1, 2, 3):
            self.add_item(BoutonNiveau(n, n == niveau, row=0))
        self.add_item(BoutonInterrupteur("actif", "Protection", actif, row=0))

        self.add_item(BoutonNav("Réglages", "gear", ReglagesView, row=1))
        self.add_item(BoutonNav("Exemptions", "badge_check",
                                ExemptionsView, row=1))
        self.add_item(BoutonNav("Alertes & logs", "heart", AlertesView, row=1))
        self.add_item(BoutonNav("Historique", "scroll_text",
                                HistoriqueView, row=1))
        self.add_item(BoutonNav("Diagnostic", "bug", DiagnosticView, row=1))
        self.add_item(BoutonFermer(row=4))

    def build_embed(self, guild) -> discord.Embed:
        conf = stockage.config(self.guild_id)
        actif = bool(conf.get("actif"))
        niveau = int(conf.get("niveau", 2))

        e = ui.embed(
            "Sécurité du serveur",
            "Le moteur de détection de MonBot : Anti-Raid, Anti-Nuke, "
            "Anti-Spam et leurs alertes avec prise en charge.",
            sous_titre=f"{guild.name if guild else 'Ce serveur'} · "
                       f"{niveaux.nom(niveau)}",
            couleur=(ui.SUCCES if actif else ui.ERREUR))

        bilan = diagnostic.bilan(guild) if guild else {}
        lignes = [f"{bilan.get(c, ('❌', ''))[0]} {nom}"
                  for c, nom, _i in CHANTIERS]
        e.add_field(name=ui.champ("Protections"),
                    value="\n".join(lignes), inline=False)

        ouverts = incidents.recents(self.guild_id, limite=5)
        if ouverts:
            lignes_inc = []
            for inc in ouverts:
                lignes_inc.append(
                    f"{evenements.emoji_severite(inc.get('severite'))} "
                    f"{evenements.libelle_type(inc.get('type', ''))} — "
                    f"{inc.get('etat', 'ouvert').replace('_', ' ')}")
            e.add_field(name=ui.champ("Incidents en cours"),
                        value="\n".join(lignes_inc), inline=False)
        else:
            e.add_field(name=ui.champ("Incidents en cours"),
                        value="Aucun incident actif", inline=False)

        if conf.get("_renfort"):
            reste = max(0, int(conf.get("_renfort_fin", 0) - time.time()))
            e.add_field(name=ui.champ("Renfort"),
                        value=f"Seuils renforcés (÷2) — encore "
                              f"{reste // 60} min", inline=False)

        e.add_field(name=ui.champ(f"Niveau {niveau}"),
                    value="\n".join(niveaux.lignes_regles(niveau)),
                    inline=False)
        e.set_footer(text=ui.SIGNATURE + " · niveau configurable ci-dessus")
        return e


class BoutonNiveau(discord.ui.Button):
    def __init__(self, niveau: int, actif: bool, row: int = 0):
        self.niveau = niveau
        super().__init__(label=f"Niveau {niveau} · "
                               f"{niveaux.infos(niveau)['nom']}",
                         emoji=ui.icone("check") if actif else None,
                         style=ui.ACTIF if actif else ui.GRIS, row=row)

    async def callback(self, interaction: discord.Interaction):
        stockage.set_param(self.view.guild_id, "niveau", self.niveau)
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class ReglagesView(BaseSecuriteView):
    def __init__(self, guild_id: int, user_id: int, guild=None):
        super().__init__(guild_id, user_id, guild)
        for i, (chantier, nom, icone) in enumerate(CHANTIERS):
            self.add_item(BoutonProtection(chantier, nom, icone,
                                           row=0 if i < 4 else 1))
        self.add_item(BoutonRetour(AccueilView))
        self.add_item(BoutonFermer())

    def build_embed(self, guild) -> discord.Embed:
        e = ui.embed(
            "Sécurité — Réglages par protection",
            "Un sous-panneau par protection : interrupteur, seuils, "
            "réponses automatiques et état réel.",
            sous_titre=guild.name if guild else "Ce serveur",
            couleur=ui.VIOLET)
        e.set_footer(text=ui.SIGNATURE)
        return e


class BoutonProtection(discord.ui.Button):
    def __init__(self, chantier: str, nom: str, icone: str, row: int):
        self.chantier = chantier
        super().__init__(label=ui.sans_emoji(nom)[:80],
                         emoji=ui.icone(icone), style=ui.GRIS, row=row)

    async def callback(self, interaction: discord.Interaction):
        vue = ProtectionView(self.view.guild_id, self.view.user_id,
                             interaction.guild, self.chantier)
        await interaction.response.edit_message(
            embed=vue.build_embed(interaction.guild), view=vue)
        vue.message = interaction.message


def ProtectionBuilder(chantier: str):
    def builder(guild_id: int, user_id: int, guild=None):
        return ProtectionView(guild_id, user_id, guild, chantier)
    return builder


class ProtectionView(BaseSecuriteView):
    def __init__(self, guild_id: int, user_id: int, guild=None,
                 chantier: str = "anti_raid"):
        super().__init__(guild_id, user_id, guild)
        self.chantier = chantier
        conf = stockage.config(guild_id)
        protection = conf.get(chantier) or {}

        self.add_item(BoutonInterrupteur(
            f"{chantier}.actif", "Protection",
            bool(protection.get("actif")), row=0))

        if chantier == "anti_raid":
            for n in (1, 2, 3):
                self.add_item(BoutonNiveau(n, n == int(conf.get("niveau", 2)),
                                           row=1))
            self.add_item(BoutonInterrupteur(
                "anti_raid.expulser_arrivants", "Expulsion des arrivants récents",
                bool(protection.get("expulser_arrivants")), row=2))
            self.add_item(BoutonModalInt(
                "Seuils de détection", "clock",
                lambda _vue: ModalInt(
                    "Seuils anti-raid", "anti_raid",
                    [
                        ("Membres de la vague", "vague_membres",
                         protection.get("vague_membres", 8)),
                        ("Fenêtre (secondes)", "vague_fenetre",
                         protection.get("vague_fenetre", 20)),
                        ("Âge récent (jours)", "comptes_recents_jours",
                         protection.get("comptes_recents_jours", 7)),
                        ("Comptes récents minimum", "comptes_min",
                         protection.get("comptes_min", 3)),
                        ("Départs rapides minimum", "seuil_depart_rapide",
                         protection.get("seuil_depart_rapide", 4)),
                    ],
                    guild_id, ProtectionBuilder("anti_raid")),
                row=3))

        elif chantier == "anti_webhook":
            self.add_item(BoutonInterrupteur(
                "anti_webhook.supprimer_suspects", "Suppression automatique",
                bool(protection.get("supprimer_suspects")), row=1))
            self.add_item(BoutonInterrupteur(
                "anti_webhook.surveillance", "Surveillance (alerte seule)",
                bool(protection.get("surveillance")), row=2))

        elif chantier == "anti_bot":
            self.add_item(SelectActionsBot(
                list(protection.get("actions") or []), row=1))

        elif chantier == "anti_lien":
            self.add_item(SelectModeLien(
                protection.get("mode_lien") or "tous", row=1))
            self.add_item(SelectActionsMessage(
                "anti_lien", list(protection.get("actions") or []), row=2))
            self.add_item(BoutonModalIds(
                "Rôles autorisés", "shield_check", ModalIds(
                    "Rôles autorisés à poster des liens (IDs)",
                    "anti_lien.roles_autorises",
                    guild_id, ProtectionBuilder("anti_lien"), mode="id"), row=3))
            self.add_item(BoutonModalIds(
                "Invitations autorisées", "shield_check", ModalIds(
                    "Invitations autorisées (codes)",
                    "anti_lien.invitations_autorisees",
                    guild_id, ProtectionBuilder("anti_lien"), mode="libre"),
                row=4))

        elif chantier == "anti_mention":
            self.add_item(BoutonInterrupteur(
                "anti_mention.everyone", "Bloquer @everyone",
                bool(protection.get("everyone")), row=1))
            self.add_item(BoutonModalInt(
                "Seuils mentions massives", "clock", lambda v: ModalInt(
                    "Mentions massives (par message)", "anti_mention",
                    [("Nombre max de membres", "max_utilisateurs",
                      protection.get("max_utilisateurs", 5)),
                     ("Nombre max de rôles", "max_roles",
                      protection.get("max_roles", 3))],
                    guild_id, ProtectionBuilder("anti_mention")), row=2))
            self.add_item(BoutonModalIds(
                "Rôles autorisés", "shield_check", ModalIds(
                    "Rôles exemptés (IDs)",
                    "anti_mention.roles_autorises",
                    guild_id, ProtectionBuilder("anti_mention"), mode="id"),
                row=3))

        self.add_item(BoutonFermer())

    def _reconstruire(self, gid: int, uid: int, guild=None):
        return ProtectionView(gid, uid, guild, self.chantier)

    def build_embed(self, guild) -> discord.Embed:
        conf = stockage.config(self.guild_id)
        protection = conf.get(self.chantier) or {}
        nom = NOM_CHANTIER.get(self.chantier, self.chantier)

        actif, operationnel, lignes_diag = \
            diagnostic.etat_protection(guild, self.chantier) if guild else \
            (bool(protection.get("actif")), bool(protection.get("actif")), [])
        couleur = (ui.SUCCES if actif and operationnel
                   else ui.AVERTISSEMENT if actif else ui.ERREUR)

        description = (lignes_diag[0] if lignes_diag
                       else "Protection inactive.")
        description += ("\n\n**Protection :** bouton Activer / Désactiver.\n"
                        "**Réglages :** selects et boutons ci-dessous.")

        e = ui.embed(
            nom, description,
            sous_titre=f"{guild.name if guild else 'Ce serveur'} · "
                       f"niveau {conf.get('niveau', 2)}",
            couleur=couleur)

        e.add_field(name=ui.champ("État"),
                    value=ui.statut(actif and operationnel,
                                    "Opérationnelle"), inline=False)
        if len(lignes_diag) > 1:
            e.add_field(name=ui.champ("Diagnostic"),
                        value="\n".join(lignes_diag[1:]), inline=False)

        clefs = _lignes_reglages(self.chantier, conf)
        if clefs:
            e.add_field(name=ui.champ("Réglages"),
                        value="\n".join(clefs), inline=False)

        e.set_footer(text=f"{ui.SIGNATURE} · les seuils s'ajustent au niveau"
                          f" (×{niveaux.facteur_seuils(conf):.2f} actuellement)")
        return e


def _lignes_reglages(chantier: str, conf: dict) -> list:
    p = conf.get(chantier) or {}
    if chantier == "anti_raid":
        niveau = int(conf.get("niveau", 2))
        vague = p.get("vague_membres", 8)
        fenetre = p.get("vague_fenetre", 20)
        recents = p.get("comptes_min", 3)
        age = p.get("comptes_recents_jours", 7)
        depart = p.get("seuil_depart_rapide", 4)
        return ["Tout le moteur (vagues, destruction, spam) est piloté "
                f"par le **niveau {niveau} — {niveaux.nom(niveau)}**",
                "Expulsion des arrivants suspects au niveau maximal : "
                + ("activée" if p.get("expulser_arrivants") else "désactivée"),
                "Aux niveaux 1 et 2, les rôles dangereux peuvent être retirés "
                "si des comptes récents sont détectés.",
                f"Vague : {vague} membres / {fenetre} s · "
                f"comptes récents : {recents} en {age} j · "
                f"départs rapides : {depart}",
                "Seuils ajustables dans **Seuils de détection**."]
    if chantier == "anti_webhook":
        return ["Détection automatique (seuils du niveau courant)",
                "Suppression automatique des webhooks suspects : "
                + ("oui" if p.get("supprimer_suspects") else "non"),
                "Mode surveillance (alerte sans suppression) : "
                + ("oui" if p.get("surveillance") else "non")]
    if chantier == "anti_bot":
        return ["Sanctions si un bot non voulu est ajouté : "
                f"{', '.join(p.get('actions') or []) or 'aucune (alerte seule)'}",
                "Tout ajout de bot est surveillé via les journaux d'audit."]
    if chantier == "anti_lien":
        clefs = _MODES_LIEN.get(p.get("mode_lien"), "tous les liens")
        n_roles = len(p.get("roles_autorises") or [])
        n_inv = len(p.get("invitations_autorisees") or [])
        return [f"Liens permis : **{clefs}**",
                "Type surveillé : invitations Discord et liens externes",
                f"Rôle(s) exempté(s) : {n_roles if n_roles else 'aucun'}",
                f"Invitation(s) autorisée(s) : {n_inv if n_inv else 'aucune'}"]
    if chantier == "anti_mention":
        n_roles = len(p.get("roles_autorises") or [])
        return [f"@everyone/@here : {'bloqués' if p.get('everyone') else 'tolérés'}",
                "Sanctions fixes : message supprimé + mute 10 minutes",
                "Seuils mentions massives : "
                f"{p.get('max_utilisateurs', 5)} membres / "
                f"{p.get('max_roles', 3)} rôles par message (au niveau actif)",
                f"Rôle(s) exempté(s) : {n_roles if n_roles else 'aucun'}"]
    return []


_MODES_LIEN = {
    "aucun": "aucun lien",
    "tous_sauf_discord": "tous sauf les liens Discord",
    "tous": "tous les liens",
}


class SelectSanction(discord.ui.Select):
    def __init__(self, actuel: str, row: int = 1):
        options = [discord.SelectOption(label=lab, value=val,
                                        default=(val == actuel))
                   for val, lab in (("aucun", "Aucune (alerte seule)"),
                                    ("retirer_roles", "Retirer les rôles dangereux"),
                                    ("expulser", "Expulser l'auteur"),
                                    ("bannir", "Bannir l'auteur"))]
        super().__init__(placeholder="Sanction…", row=row,
                         min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        stockage.set_param(self.view.guild_id, "anti_nuke.sanction",
                           self.values[0])
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class SelectModeLien(discord.ui.Select):
    def __init__(self, actuel: str, row: int = 1):
        actuel = {"bloquer_tous": "aucun", "liste_blanche": "tous_sauf_discord"
                  }.get(actuel, actuel)
        options = [discord.SelectOption(label=lab, value=val,
                                        default=(val == actuel))
                   for val, lab in (("aucun", "Aucun lien autorisé"),
                                    ("tous_sauf_discord",
                                     "Tous sauf les liens Discord"),
                                    ("tous", "Tous les liens autorisés"))]
        super().__init__(placeholder="Quels liens sont permis ?…", row=row,
                         min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        stockage.set_param(self.view.guild_id, "anti_lien.mode_lien",
                           self.values[0])
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class SelectActionsMessage(discord.ui.Select):
    def __init__(self, chantier: str, actuels: list, row: int = 2):
        self.chantier = chantier
        options = [discord.SelectOption(label=lab, value=val,
                                        default=(val in actuels))
                   for val, lab in ACTIONS_MESSAGE]
        super().__init__(placeholder="Réponses automatiques…", row=row,
                         min_values=0, max_values=2, options=options)

    async def callback(self, interaction: discord.Interaction):
        stockage.set_param(self.view.guild_id, f"{self.chantier}.actions",
                           list(self.values))
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class SelectActionsBot(discord.ui.Select):
    def __init__(self, actuels: list, row: int = 1):
        options = [discord.SelectOption(label=lab, value=val,
                                        default=(val in actuels))
                   for val, lab in ACTIONS_BOT]
        super().__init__(placeholder="Actions Anti-Bot (alerte seule si vide)…",
                         row=row, min_values=0, max_values=4, options=options)

    async def callback(self, interaction: discord.Interaction):
        stockage.set_param(self.view.guild_id, "anti_bot.actions",
                           list(self.values))
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class SelectBotsAutorises(discord.ui.Select):
    def __init__(self, guild_id: int, guild=None, row: int = 2):
        raise NotImplementedError(
            "SelectBotsAutorises retiré du panneau Anti-Bot (à la demande).")


class ExemptionsView(BaseSecuriteView):
    def __init__(self, guild_id: int, user_id: int, guild=None):
        super().__init__(guild_id, user_id, guild)
        self.add_item(SelectExemptUtilisateur(row=0))
        self.add_item(SelectExemptRole(row=1))
        self.add_item(SelectExemptSalon(row=2))
        self.add_item(SelectRetrait(guild_id, guild, row=3))
        self.add_item(BoutonRetour(AccueilView))
        self.add_item(BoutonFermer())

    def build_embed(self, guild) -> discord.Embed:
        conf = stockage.config(self.guild_id)
        exemp = conf.get("exemptions") or {}
        e = ui.embed(
            "Sécurité — Exemptions & confiance",
            "Ces membres, rôles et salons ne sont JAMAIS analysés ni "
            "sanctionnés par les protections (anti-faux-positifs).",
            sous_titre=guild.name if guild else "Ce serveur",
            couleur=ui.VIOLET)
        e.add_field(name=ui.champ("Utilisateurs"),
                    value="\n".join(f"<@{i}>" for i in
                                    (exemp.get("utilisateurs") or [])[:15])
                    or "Aucun", inline=False)
        e.add_field(name=ui.champ("Rôles"),
                    value="\n".join(f"<@&{i}>" for i in
                                    (exemp.get("roles") or [])[:15]) or "Aucun",
                    inline=False)
        e.add_field(name=ui.champ("Salons"),
                    value="\n".join(f"<#{i}>" for i in
                                    (exemp.get("salons") or [])[:15]) or "Aucun",
                    inline=False)
        e.set_footer(text=ui.SIGNATURE)
        return e


class SelectExemptUtilisateur(discord.ui.UserSelect):
    def __init__(self, row: int = 0):
        super().__init__(placeholder="Ajouter des membres exemptés…",
                         row=row, min_values=1, max_values=5)

    async def callback(self, interaction: discord.Interaction):
        liste = list(stockage.get_param(self.view.guild_id,
                                        "exemptions.utilisateurs", []) or [])
        for utilisateur in self.values:
            if utilisateur.id not in liste:
                liste.append(utilisateur.id)
        stockage.set_param(self.view.guild_id, "exemptions.utilisateurs",
                           liste[:50])
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class SelectExemptRole(discord.ui.RoleSelect):
    def __init__(self, row: int = 1):
        super().__init__(placeholder="Ajouter des rôles exemptés…",
                         row=row, min_values=1, max_values=5)

    async def callback(self, interaction: discord.Interaction):
        liste = list(stockage.get_param(self.view.guild_id,
                                        "exemptions.roles", []) or [])
        for role in self.values:
            if role.id not in liste:
                liste.append(role.id)
        stockage.set_param(self.view.guild_id, "exemptions.roles",
                           liste[:50])
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class SelectExemptSalon(discord.ui.ChannelSelect):
    def __init__(self, row: int = 2):
        super().__init__(placeholder="Ajouter des salons exemptés…",
                         row=row, min_values=1, max_values=5)

    async def callback(self, interaction: discord.Interaction):
        liste = list(stockage.get_param(self.view.guild_id,
                                        "exemptions.salons", []) or [])
        for salon in self.values:
            if salon.id not in liste:
                liste.append(salon.id)
        stockage.set_param(self.view.guild_id, "exemptions.salons",
                           liste[:50])
        stockage.flush_config()
        await self.view._rafraichir(interaction)


class SelectRetrait(discord.ui.Select):
    def __init__(self, guild_id: int, guild=None, row: int = 3):
        exemp = (stockage.config(guild_id).get("exemptions") or {})
        options = []
        for i in (exemp.get("utilisateurs") or [])[:10]:
            options.append(discord.SelectOption(
                label=_nom_entite(guild, i, "utilisateur"),
                value=f"u:{i}"))
        for r in (exemp.get("roles") or [])[:10]:
            options.append(discord.SelectOption(
                label=_nom_entite(guild, r, "role"), value=f"r:{r}"))
        for s in (exemp.get("salons") or [])[:5]:
            options.append(discord.SelectOption(
                label=_nom_entite(guild, s, "salon"), value=f"s:{s}"))
        if options:
            super().__init__(placeholder="Retirer une exemption…", row=row,
                             min_values=0, max_values=1, options=options[:25])
        else:
            super().__init__(placeholder="Rien à retirer", row=row,
                             min_values=0, max_values=0,
                             options=[discord.SelectOption(
                                 label="(aucune exemption enregistrée)",
                                 value="aucune")])

    async def callback(self, interaction: discord.Interaction):
        val = (self.values or [""])[0]
        if not val or val == "aucune":
            await self.view._rafraichir(interaction)
            return
        type_ent, brut = val.split(":", 1)
        chemin = {"u": "exemptions.utilisateurs",
                  "r": "exemptions.roles",
                  "s": "exemptions.salons"}[type_ent]
        liste = list(stockage.get_param(self.view.guild_id, chemin, []) or [])
        if int(brut) in liste:
            liste.remove(int(brut))
        stockage.set_param(self.view.guild_id, chemin, liste)
        stockage.flush_config()
        await self.view._rafraichir(interaction)


def _nom_entite(guild, ident: int, genre: str) -> str:
    if guild is not None:
        if genre == "utilisateur":
            membre = guild.get_member(ident)
            if membre is not None:
                return membre.display_name[:80]
        elif genre == "role":
            role = guild.get_role(ident)
            if role is not None:
                return role.name[:80]
        else:
            salon = guild.get_channel(ident)
            if salon is not None:
                return salon.name[:80]
    return f"ID {ident}"


class AlertesView(BaseSecuriteView):
    def __init__(self, guild_id: int, user_id: int, guild=None):
        super().__init__(guild_id, user_id, guild)
        self.add_item(BoutonRetour(AccueilView))
        self.add_item(BoutonFermer())

    def build_embed(self, guild) -> discord.Embed:
        conf = stockage.config(self.guild_id)
        e = ui.embed(
            "Alertes & logs",
            "L'Anti-Raid agit seul : aucun message n'est envoyé au serveur "
            "de support. Les incidents sont écrits dans les logs de CE "
            "serveur, si ses logs sont activés.",
            sous_titre=f"{guild.name if guild else 'Ce serveur'} · "
                       f"{niveaux.nom(conf.get('niveau', 2))}",
            couleur=ui.VIOLET)

        e.add_field(
            name=ui.champ("Destination"),
            value=("Catégorie « MonBot » → salon des protections "
                   "(/config → Logs)." if guild
                   else "Visible sur un serveur."),
            inline=False)

        niv = int(conf.get("niveau", 2))
        infos_n = niveaux.infos(niv)
        e.add_field(name=ui.champ("Rythme des logs"), value="\n".join([
            f"Fusion entre deux faits du même type : "
            f"{infos_n['cooldown_alerte']} s",
            "Un log à l'ouverture, puis un seul à chaque aggravation",
            "Aucune mention de rôle dans les logs",
        ]), inline=False)

        e.set_footer(text=ui.SIGNATURE)
        return e


def AlertesBuilder():
    def builder(gid: int, uid: int, guild=None):
        return AlertesView(gid, uid, guild)
    return builder


class HistoriqueView(BaseSecuriteView):
    def __init__(self, guild_id: int, user_id: int, guild=None):
        super().__init__(guild_id, user_id, guild)
        self.add_item(BoutonActualiser())
        self.add_item(BoutonRetour(AccueilView))
        self.add_item(BoutonFermer())

    def build_embed(self, guild) -> discord.Embed:
        e = ui.embed(
            "Historique des incidents",
            "Les incidents récents, puis le journal des actions de "
            "sécurité.",
            sous_titre=guild.name if guild else "Ce serveur",
            couleur=ui.VIOLET)

        items = incidents.recents(self.guild_id, limite=6, resolu_inclu=True)
        if items:
            lignes = []
            for inc in items:
                etat = inc.get("etat", "ouvert").replace("_", " ")
                quand = inc.get("ouvert_a") or inc.get("maj_a") or 0
                lignes.append(
                    f"{evenements.emoji_severite(inc.get('severite'))} "
                    f"{evenements.libelle_type(inc.get('type', ''))} — "
                    f"{etat} · <t:{int(quand)}:R>")
            e.add_field(name=ui.champ("Incidents récents"),
                        value="\n".join(lignes), inline=False)
        else:
            e.add_field(name=ui.champ("Incidents récents"),
                        value="Aucun incident enregistré", inline=False)

        journal = stockage.lire_historique(self.guild_id, limite=8)
        if journal:
            lignes_j = [f"▪ <t:{int(j.get('t', 0))}:R> — "
                        f"{str(j.get('texte', ''))[:100]}" for j in journal]
            e.add_field(name=ui.champ("Journal de sécurité"),
                        value="\n".join(lignes_j), inline=False)

        e.set_footer(text=ui.SIGNATURE)
        return e


class DiagnosticView(BaseSecuriteView):
    def __init__(self, guild_id: int, user_id: int, guild=None):
        super().__init__(guild_id, user_id, guild)
        self.add_item(BoutonActualiser())
        self.add_item(BoutonRetour(AccueilView))
        self.add_item(BoutonFermer())

    def build_embed(self, guild) -> discord.Embed:
        e = ui.embed(
            "Diagnostic de la sécurité",
            "L'état RÉEL : permissions vérifiées à l'instant, pas ce que "
            "la config promet.",
            sous_titre=guild.name if guild else "Ce serveur",
            couleur=ui.VIOLET)

        if guild is None:
            e.add_field(name=ui.champ("Diagnostic"),
                        value="Disponible en serveur uniquement",
                        inline=False)
            return e

        for chantier, nom, _icone in CHANTIERS:
            _actif, _op, lignes = diagnostic.etat_protection(guild, chantier)
            e.add_field(name=ui.champ(nom),
                        value="\n".join(lignes) or "—", inline=False)

        try:
            from cogs.journaux import est_actif as logs_actifs
            actif_logs = logs_actifs(guild.id, "mybot_protection")
        except Exception:
            actif_logs = False
        e.add_field(
            name=ui.champ("Logs des protections"),
            value=(ui.statut(actif_logs, "Écriture dans les logs du serveur")
                   + "\nActive-les dans /config → Logs → MonBot."),
            inline=False)

        e.set_footer(text=ui.SIGNATURE)
        return e

