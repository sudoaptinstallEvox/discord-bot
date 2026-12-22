## By j6hf - journaux.py
## Pas de betises avec mon bot

import asyncio
import datetime
import time
import traceback

import discord
from discord.ext import commands

from core import ui
from core.stockage import logs_config, sauvegarder_json, LOGS_FILE
from core.erreurs import message_erreur

CATEGORIE_NOM = "📋・LOGS BOT"


CATEGORIES_SALONS = {
    "membres": "👥・logs-membres",
    "messages": "💬・logs-messages",
    "moderation": "🔨・logs-moderation",
    "roles": "🎭・logs-roles",
    "salons": "📁・logs-salons",
    "serveur": "🛡️・logs-serveur",
    "vocaux": "🔊・logs-vocaux",
    "mybot": "⚙️・logs-mybot",
}

EVENTS = {
    "member_join": ("membres", "Arrivée d'un membre"),
    "member_leave": ("membres", "Départ d'un membre"),
    "member_ban": ("membres", "Bannissement"),
    "member_unban": ("membres", "Débannissement"),
    "member_nick": ("membres", "Pseudo modifié"),
    "member_roles": ("membres", "Rôles modifiés"),
    "member_username": ("membres", "Nom d'utilisateur modifié"),
    "member_update": ("membres", "Infos membre mises à jour"),
    "msg_delete": ("messages", "Message supprimé (+salon+contenu)"),
    "msg_edit": ("messages", "Message modifié (avant/après)"),
    "msg_bulk": ("messages", "Suppression groupée"),
    "msg_webhook": ("messages", "Message webhook"),
    "mod_ban": ("moderation", "Ban (modération)"),
    "mod_unban": ("moderation", "Unban (modération)"),
    "mod_kick": ("moderation", "Expulsion détectée"),
    "mod_timeout": ("moderation", "Timeout appliqué"),
    "mod_untimeout": ("moderation", "Timeout retiré"),
    "mod_mybots_cmd": ("moderation", "Commandes /ban /kick /clear"),
    "role_create": ("roles", "Rôle créé"),
    "role_delete": ("roles", "Rôle supprimé"),
    "role_update": ("roles", "Rôle modifié"),
    "role_perm": ("roles", "Permissions de rôle modifiées"),
    "member_role_add": ("roles", "Rôle ajouté à un membre"),
    "member_role_remove": ("roles", "Rôle retiré à un membre"),
    "channel_perm": ("roles", "Permissions de salon modifiées"),
    "channel_create": ("salons", "Salon créé"),
    "channel_delete": ("salons", "Salon supprimé"),
    "channel_update": ("salons", "Salon modifié"),
    "category_create": ("salons", "Catégorie créée"),
    "category_delete": ("salons", "Catégorie supprimée"),
    "channel_move": ("salons", "Salon déplacé de catégorie"),
    "channel_settings": ("salons", "Réglages salon importants"),
    "guild_name": ("serveur", "Nom du serveur modifié"),
    "guild_settings": ("serveur", "Réglages serveur modifiés"),
    "guild_icon": ("serveur", "Icône du serveur"),
    "webhook_create": ("serveur", "Webhook créé"),
    "webhook_delete": ("serveur", "Webhook supprimé"),
    "invite_create": ("serveur", "Invitation créée"),
    "invite_delete": ("serveur", "Invitation supprimée"),
    "guild_security": ("serveur", "Sécurité modifiée"),
    "voice_join": ("vocaux", "Connexion vocal"),
    "voice_leave": ("vocaux", "Déconnexion vocal"),
    "voice_move": ("vocaux", "Déplacement vocal"),
    "voice_mute": ("vocaux", "Micro activé/coupé"),
    "voice_deaf": ("vocaux", "Casque activé/coupé"),
    "voice_force": ("vocaux", "Déplacement/expulsion forcée"),
    "mybot_ticket": ("mybot", "Tickets (création/fermeture)"),
    "mybot_service": ("mybot", "Prise/Fin de service"),
    "mybot_modo": ("mybot", "Commandes de modération MonBot"),
    "mybot_protection": ("mybot", "Protections (raid/nuke/honeypot)"),
    "mybot_config": ("mybot", "Configs MonBot modifiées"),
}

PAGE1 = [
    ("Membres", "membres"),
    ("Messages", "messages"),
    ("Modération", "moderation"),
    ("Rôles", "roles"),
]
PAGE2 = [
    ("Salons", "salons"),
    ("Serveur", "serveur"),
    ("Vocaux", "vocaux"),
    ("MonBot", "mybot"),
]


def options_pour_categorie(categorie):
    opts = []
    for cle, (cat, label) in EVENTS.items():
        if cat == categorie:
            opts.append(discord.SelectOption(label=label[:100], value=cle))
    return opts[:25]


def get_conf(guild_id: int) -> dict:
    conf = logs_config.setdefault(str(guild_id), {})
    conf.setdefault("actif", False)
    if "events" not in conf or not conf["events"]:
        conf["events"] = sorted(EVENTS.keys())
    conf.setdefault("categorie_id", None)
    conf.setdefault("salons", {})
    if not isinstance(conf["events"], list):
        conf["events"] = sorted(EVENTS.keys())
    if not isinstance(conf["salons"], dict):
        conf["salons"] = {}
    return conf


def sauvegarder():
    sauvegarder_json(LOGS_FILE, logs_config)


def est_actif(guild_id: int, cle: str) -> bool:
    conf = logs_config.get(str(guild_id))
    if not conf or not conf.get("actif"):
        return False
    return cle in (conf.get("events") or [])


def categories_actives(guild_id: int) -> set:
    conf = logs_config.get(str(guild_id))
    if not conf or not conf.get("actif"):
        return set()
    cats = set()
    for cle in (conf.get("events") or []):
        info = EVENTS.get(cle)
        if info:
            cats.add(info[0])
    return cats


def est_salon_log(guild_id: int, channel_id: int | None) -> bool:
    if not channel_id:
        return False
    conf = logs_config.get(str(guild_id))
    if not conf:
        return False
    if conf.get("categorie_id") == channel_id:
        return True
    return channel_id in (conf.get("salons") or {}).values()


def tronquer(texte, limite=1000):
    if texte is None:
        return "*indisponible*"
    texte = str(texte)
    if len(texte) > limite:
        return texte[:limite - 3] + "..."
    return texte if texte else "*vide*"


def safe(texte):
    if texte is None:
        return "*indisponible*"
    t = str(texte)
    t = t.replace("@everyone", "@\u200beveryone").replace("@here", "@\u200bhere")
    return tronquer(t)


def horodatage():
    ts = int(time.time())
    return f"<t:{ts}:F> (<t:{ts}:R>)"


def mention_et_id(user) -> str:
    try:
        return f"{user} ({user.mention} · `{user.id}`)"
    except Exception:
        return f"`{getattr(user, 'id', '?')}`"


async def audit_author(guild: discord.Guild, action: discord.AuditLogAction,
                       target_id: int | None, delai_s: int = 12):
    if guild is None or target_id is None:
        return None, None
    try:
        me = guild.me
        if me is None or not me.guild_permissions.view_audit_log:
            return None, None
    except Exception:
        return None, None
    try:
        limite = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=delai_s)
        async for entree in guild.audit_logs(limit=5, action=action):
            try:
                cible_id = entree.target.id if entree.target else None
            except Exception:
                cible_id = None
            if cible_id != target_id:
                continue
            try:
                if entree.created_at < limite:
                    continue
            except Exception:
                pass
            raison = getattr(entree, "reason", None)
            return entree.user, raison
    except (discord.Forbidden, discord.HTTPException):
        return None, None
    except Exception:
        traceback.print_exc()
    return None, None


_dedup = {}


def deja_envoye(guild_id: int, cle: str, cible: int | str, fenetre_s: int = 5) -> bool:
    maintenant = time.time()
    k = (guild_id, cle, str(cible))
    dernier = _dedup.get(k, 0)
    if maintenant - dernier < fenetre_s:
        return True
    _dedup[k] = maintenant
    if len(_dedup) > 3000:
        seuil = maintenant - 60
        for kk, tt in list(_dedup.items()):
            if tt < seuil:
                del _dedup[kk]
            if len(_dedup) <= 2000:
                break
    return False


async def envoyer(guild: discord.Guild, cle: str, embed: discord.Embed):
    try:
        if guild is None:
            return
        if not est_actif(guild.id, cle):
            return
        info = EVENTS.get(cle)
        if not info:
            return
        categorie = info[0]
        conf = logs_config.get(str(guild.id))
        if not conf:
            return
        salon_id = (conf.get("salons") or {}).get(categorie)
        if not salon_id:
            return
        salon = guild.get_channel(salon_id)
        if salon is None:
            try:
                salon = await guild.fetch_channel(salon_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                print(f"[logs] salon manquant {categorie}={salon_id} sur {guild.name}")
                return
        if not isinstance(salon, discord.TextChannel):
            return
        perms = salon.permissions_for(guild.me) if guild.me else None
        if perms is not None and (not perms.send_messages or not perms.embed_links):
            print(f"[logs] permissions insuffisantes dans #{salon.name} sur {guild.name}")
            return
        embed.timestamp = datetime.datetime.now(datetime.timezone.utc)
        await salon.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    except (discord.Forbidden, discord.NotFound):
        pass
    except discord.HTTPException as e:
        print(f"[logs] HTTP {cle} : {e}")
    except Exception:
        traceback.print_exc()


def base_embed(titre: str, description: str | None = None) -> discord.Embed:
    return ui.embed(titre, description, sous_titre="Logs MonBot")


async def log_mybot(guild: discord.Guild, cle: str, titre: str, description: str,
                    cible=None, auteur=None, salon=None, raison=None, extra: dict | None = None):
    try:
        if guild is None or cle not in EVENTS:
            return
        e = base_embed(titre, description)
        if cible is not None:
            e.add_field(name=ui.champ("Cible"), value=mention_et_id(cible)[:1024], inline=False)
        if auteur is not None:
            e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024], inline=False)
        if salon is not None:
            try:
                e.add_field(name=ui.champ("Salon"), value=f"{salon.mention} (`{salon.id}`)"[:1024], inline=False)
            except Exception:
                pass
        if raison:
            e.add_field(name=ui.champ("Raison"), value=safe(raison)[:1024], inline=False)
        if extra:
            for k, v in list(extra.items())[:5]:
                e.add_field(name=ui.champ(str(k)[:256]), value=str(v)[:1024], inline=False)
        e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
        await envoyer(guild, cle, e)
    except Exception:
        traceback.print_exc()


async def creer_ou_reparer(guild: discord.Guild) -> tuple[str, list]:
    conf = get_conf(guild.id)
    cats = categories_actives(guild.id)
    if not cats:
        return "Aucun type de log activé : rien à créer.", []

    me = guild.me
    if me is None or not me.guild_permissions.manage_channels:
        raise PermissionError("Permission Gérer les salons requise.")

    categorie = None
    if conf.get("categorie_id"):
        categorie = guild.get_channel(conf["categorie_id"])
        if categorie is not None and not isinstance(categorie, discord.CategoryChannel):
            categorie = None
    if categorie is None:
        for c in guild.categories:
            if c.name == CATEGORIE_NOM:
                categorie = c
                break
    overwrites = None
    if categorie is None:
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, embed_links=True,
                read_message_history=True, manage_channels=True, manage_messages=True,
            ),
        }
        try:
            for role in guild.roles:
                if role.is_default() or role.managed:
                    continue
                if role.permissions.administrator and role < me.top_role:
                    overwrites[role] = discord.PermissionOverwrite(view_channel=True, read_message_history=True)
        except Exception:
            pass
        try:
            categorie = await guild.create_category(
                CATEGORIE_NOM, overwrites=overwrites, reason="Logs MonBot : création catégorie"
            )
        except discord.Forbidden:
            raise PermissionError("Permission Gérer les salons requise.")
        conf["categorie_id"] = categorie.id
    else:
        conf["categorie_id"] = categorie.id
        try:
            await categorie.set_permissions(guild.default_role, view_channel=False,
                                            reason="Logs MonBot : confidentialité")
            await categorie.set_permissions(me, view_channel=True, send_messages=True,
                                            embed_links=True, read_message_history=True,
                                            manage_messages=True, reason="Logs MonBot : permissions bot")
        except (discord.Forbidden, discord.HTTPException):
            pass

    crees = []
    for cat in sorted(cats):
        nom = CATEGORIES_SALONS[cat]
        existant_id = (conf.get("salons") or {}).get(cat)
        salon = guild.get_channel(existant_id) if existant_id else None
        if salon is None or not isinstance(salon, discord.TextChannel):
            trouve = None
            for s in getattr(categorie, "text_channels", []):
                if s.name == nom or s.name == nom.split("・", 1)[-1]:
                    trouve = s
                    break
            if trouve is None:
                for s in guild.text_channels:
                    if s.name == nom and s.category_id == categorie.id:
                        trouve = s
                        break
            if trouve is not None:
                conf["salons"][cat] = trouve.id
                continue
            try:
                nouveau = await guild.create_text_channel(
                    nom, category=categorie, reason=f"Logs MonBot : salon {cat}",
                )
                try:
                    await nouveau.send(
                        embed=ui.embed(
                            "Salon de logs prêt",
                            f"Ce salon recevra les événements **{cat}**.\n\n"
                            "-# Seuls le staff et le bot y ont accès.",
                        ),
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                except (discord.Forbidden, discord.HTTPException):
                    pass
                conf["salons"][cat] = nouveau.id
                crees.append(nouveau.mention)
            except discord.Forbidden:
                raise PermissionError(f"Permission manquante pour créer {nom}.")
    sauvegarder()
    if crees:
        return f"Catégorie {categorie.mention} prête. Salons créés : {', '.join(crees)}.", crees
    return f"Catégorie {categorie.mention} vérifiée. Aucun doublon créé.", []


class LogsSelect(discord.ui.Select):
    def __init__(self, guild_id: int, categorie: str, titre: str, ligne: int = 0):
        conf = get_conf(guild_id)
        actifs = set(conf.get("events") or [])
        super().__init__(
            placeholder=f"{titre} : choisir...",
            options=options_pour_categorie(categorie),
            min_values=0,
            max_values=len(options_pour_categorie(categorie)),
            row=ligne,
        )
        self.guild_id = guild_id
        self.categorie = categorie
        for opt in self.options:
            if opt.value in actifs:
                opt.default = True

    async def callback(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        try:
            conf = get_conf(self.guild_id)
            autres = [e for e in (conf.get("events") or [])
                      if EVENTS.get(e, (None,))[0] != self.categorie]
            conf["events"] = sorted(set(autres) | set(self.values))
            sauvegarder()
            if conf.get("actif") and self.values:
                try:
                    await creer_ou_reparer(interaction.guild)
                except Exception:
                    traceback.print_exc()
            await interaction.followup.send(
                f"**{self.categorie}** enregistré : {len(self.values)} événement(s).",
                ephemeral=True,
            )
        except Exception:
            traceback.print_exc()
            try:
                await interaction.followup.send("Erreur d'enregistrement.", ephemeral=True)
            except Exception:
                pass


class LogsSelectPage(discord.ui.View):
    def __init__(self, guild: discord.Guild, page: int):
        super().__init__(timeout=300)
        self.guild = guild
        self.page = page
        groupes = PAGE1 if page == 1 else PAGE2
        for i, (titre, cat) in enumerate(groupes):
            self.add_item(LogsSelect(guild.id, cat, titre, ligne=i))

    @discord.ui.button(label="Créer / Réparer", emoji=ui.icone("gear"), style=discord.ButtonStyle.green, row=4)
    async def creer(self, interaction, button):
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        try:
            msg, _ = await creer_ou_reparer(interaction.guild)
            await interaction.followup.send(msg, ephemeral=True)
        except PermissionError as e:
            await interaction.followup.send(f"Permissions insuffisantes : {message_erreur(e)}", ephemeral=True)
        except Exception as e:
            traceback.print_exc()
            try:
                await interaction.followup.send(f"Erreur : `{message_erreur(e)}`", ephemeral=True)
            except Exception:
                pass

    @discord.ui.button(label="Autre page", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=4)
    async def autre_page(self, interaction, button):
        if self.page == 1:
            await interaction.response.edit_message(
                embed=build_select_embed(self.guild, 2), view=LogsSelectPage(self.guild, 2)
            )
        else:
            await interaction.response.edit_message(
                embed=build_select_embed(self.guild, 1), view=LogsSelectPage(self.guild, 1)
            )

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=4)
    async def retour(self, interaction, button):
        view = LogsMainView(self.guild)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


def build_select_embed(guild: discord.Guild, page: int) -> discord.Embed:
    conf = get_conf(guild.id)
    actifs = set(conf.get("events") or [])
    lignes = []
    for titre, cat in (PAGE1 if page == 1 else PAGE2):
        nb_tot = len(options_pour_categorie(cat))
        nb_on = sum(1 for e in actifs if EVENTS.get(e, (None,))[0] == cat)
        lignes.append(f"**{titre}** : {nb_on}/{nb_tot} activé(s)")
    return ui.embed(
        f"Logs — Choix (page {page}/2)",
        "Tout est coché par défaut : décoche juste ce que tu ne veux pas. "
        "L'enregistrement est immédiat, les salons se créent tout seuls.\n\n"
        + "\n".join(lignes)
        + "\n\nSi un salon manque, clique **Créer / Réparer**.",
        sous_titre="Panneau d'administration",
    )


class LogsMainView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self.maj_bouton()

    def maj_bouton(self):
        actif = get_conf(self.guild.id)["actif"]
        self.toggle.label = "Désactiver" if actif else "Activer"
        self.toggle.style = discord.ButtonStyle.red if actif else discord.ButtonStyle.green

    def build_embed(self):
        conf = get_conf(self.guild.id)
        actifs = set(conf.get("events") or [])
        if actifs:
            par_cat = {}
            for e in actifs:
                cat = EVENTS.get(e, ("?",))[0]
                par_cat.setdefault(cat, 0)
                par_cat[cat] += 1
            resume = "\n".join(f"**{c}** : {n} événement(s) → "
                               f"{'<#'+str((conf.get('salons') or {}).get(c))+'>' if (conf.get('salons') or {}).get(c) else '*salon à créer*'}"
                               for c, n in sorted(par_cat.items()))
        else:
            resume = "*Aucun événement activé.*"
        cat_txt = f"<#{conf['categorie_id']}>" if conf.get("categorie_id") else "*non créée*"
        return ui.embed(
            "Configuration — Logs",
            f"**Statut :** {'Activé' if conf['actif'] else 'Désactivé'}\n"
            f"**Catégorie :** {cat_txt}\n"
            f"**Événements :** {len(actifs)}/{len(EVENTS)}\n\n{resume}\n\n"
            "1. Clique **Activer** : la catégorie + les salons se créent tout seuls.\n"
            "2. Décoche dans **Choisir les logs** ce que tu ne veux pas.",
            sous_titre="Panneau d'administration",
        )

    @discord.ui.button(label="Activer", emoji=ui.icone("check"), row=0)
    async def toggle(self, interaction, button):
        conf = get_conf(self.guild.id)
        conf["actif"] = not conf["actif"]
        sauvegarder()
        self.maj_bouton()
        try:
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
        except Exception:
            traceback.print_exc()
            return
        try:
            await log_mybot(interaction.guild, "mybot_config", "Config logs modifiée",
                            f"Logs {'activés' if conf['actif'] else 'désactivés'} par {interaction.user.mention}.",
                            auteur=interaction.user)
        except Exception:
            pass
        if conf["actif"]:
            try:
                msg, _ = await creer_ou_reparer(interaction.guild)
            except PermissionError as e:
                msg = f"Activé, mais salons non créés : {message_erreur(e)}"
            except Exception as e:
                traceback.print_exc()
                msg = f"Activé, mais erreur pendant la création des salons : `{message_erreur(e)}`"
            try:
                await interaction.followup.send(msg, ephemeral=True)
            except Exception:
                pass

    @discord.ui.button(label="Choisir les logs", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=0)
    async def choisir(self, interaction, button):
        await interaction.response.edit_message(
            embed=build_select_embed(self.guild, 1), view=LogsSelectPage(self.guild, 1)
        )


async def config_logs(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    try:
        from cogs.permissions import acces_panneau
        ok, raison = acces_panneau(interaction, "config.logs")
        if not ok:
            await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            return
    except Exception:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Permission administrateur requise.", ephemeral=True)
            return
    view = LogsMainView(interaction.guild)
    await interaction.response.send_message(embed=ui.vignette_bot(interaction, view.build_embed()), view=view, ephemeral=True)
    try:
        conf = get_conf(interaction.guild.id)
        if conf.get("actif"):
            asyncio.create_task(_reparer_silencieux(interaction.guild))
    except Exception:
        pass


async def _reparer_silencieux(guild):
    try:
        await creer_ou_reparer(guild)
    except Exception:
        traceback.print_exc()


class LogsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        try:
            if est_actif(member.guild.id, "member_join") and not deja_envoye(member.guild.id, "member_join", member.id):
                e = base_embed("Membre arrivé", f"{mention_et_id(member)}\nCompte créé le <t:{int(member.created_at.timestamp())}:F>")
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(member.guild, "member_join", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        try:
            g = member.guild
            auteur, raison = await audit_author(g, discord.AuditLogAction.kick, member.id)
            if auteur is not None and est_actif(g.id, "mod_kick") and not deja_envoye(g.id, "mod_kick", member.id):
                e = base_embed("Membre expulsé", mention_et_id(member))
                e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024], inline=False)
                if raison:
                    e.add_field(name=ui.champ("Raison"), value=safe(raison)[:1024], inline=False)
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(g, "mod_kick", e)
                try:
                    await log_mybot(g, "mybot_modo", "Expulsion", f"{mention_et_id(member)} par {mention_et_id(auteur)}.", cible=member, auteur=auteur, raison=raison)
                except Exception:
                    pass
            if est_actif(g.id, "member_leave") and not deja_envoye(g.id, "member_leave", member.id):
                e = base_embed("Membre parti", mention_et_id(member))
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(g, "member_leave", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user):
        try:
            auteur, raison = await audit_author(guild, discord.AuditLogAction.ban, user.id)
            for cle in ("member_ban", "mod_ban"):
                if est_actif(guild.id, cle) and not deja_envoye(guild.id, cle, user.id):
                    e = base_embed("Membre banni", mention_et_id(user))
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    if raison:
                        e.add_field(name=ui.champ("Raison"), value=safe(raison)[:1024], inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, cle, e)
            if auteur and est_actif(guild.id, "mod_mybots_cmd"):
                await log_mybot(guild, "mod_mybots_cmd", "Ban détecté", f"{mention_et_id(user)} par {mention_et_id(auteur)}.", cible=user, auteur=auteur, raison=raison)
            if auteur and est_actif(guild.id, "mybot_modo"):
                await log_mybot(guild, "mybot_modo", "Ban détecté", f"{mention_et_id(user)} par {mention_et_id(auteur)}.", cible=user, auteur=auteur, raison=raison)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user):
        try:
            auteur, raison = await audit_author(guild, discord.AuditLogAction.unban, user.id)
            for cle in ("member_unban", "mod_unban"):
                if est_actif(guild.id, cle) and not deja_envoye(guild.id, cle, user.id):
                    e = base_embed("Membre débanni", mention_et_id(user))
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    if raison:
                        e.add_field(name=ui.champ("Raison"), value=safe(raison)[:1024], inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, cle, e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_member_update(self, avant: discord.Member, apres: discord.Member):
        try:
            g = apres.guild
            if avant.nick != apres.nick and est_actif(g.id, "member_nick"):
                if not deja_envoye(g.id, "member_nick", apres.id):
                    e = base_embed("Pseudo modifié", mention_et_id(apres))
                    e.add_field(name=ui.champ("Avant"), value=safe(avant.nick or "*aucun*")[:1024], inline=False)
                    e.add_field(name=ui.champ("Après"), value=safe(apres.nick or "*aucun*")[:1024], inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "member_nick", e)
            av = set(r.id for r in avant.roles)
            ap = set(r.id for r in apres.roles)
            if av != ap:
                ajoutes = [g.get_role(i) for i in (ap - av)]
                retires = [g.get_role(i) for i in (av - ap)]
                if est_actif(g.id, "member_roles") and not deja_envoye(g.id, "member_roles", f"{apres.id}{sorted(ap)}"):
                    e = base_embed("Rôles modifiés", mention_et_id(apres))
                    if ajoutes:
                        e.add_field(name=ui.champ("Ajoutés"), value=", ".join(r.mention if r else "`?`" for r in ajoutes)[:1024], inline=False)
                    if retires:
                        e.add_field(name=ui.champ("Retirés"), value=", ".join(r.mention if r else "`?`" for r in retires)[:1024], inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "member_roles", e)
                if ajoutes and est_actif(g.id, "member_role_add"):
                    for r in ajoutes:
                        if not deja_envoye(g.id, "member_role_add", f"{apres.id}-{getattr(r, 'id', '?')}"):
                            e2 = base_embed("Rôle ajouté", f"{mention_et_id(apres)}\nRôle : {r.mention if r else '?'} (`{getattr(r, 'id', '?')}`)")
                            e2.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                            await envoyer(g, "member_role_add", e2)
                if retires and est_actif(g.id, "member_role_remove"):
                    for r in retires:
                        if not deja_envoye(g.id, "member_role_remove", f"{apres.id}-{getattr(r, 'id', '?')}"):
                            e2 = base_embed("Rôle retiré", f"{mention_et_id(apres)}\nRôle : {r.mention if r else '?'} (`{getattr(r, 'id', '?')}`)")
                            e2.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                            await envoyer(g, "member_role_remove", e2)
            if avant.timed_out_until != apres.timed_out_until:
                if apres.timed_out_until and (not avant.timed_out_until or apres.timed_out_until > avant.timed_out_until):
                    if est_actif(g.id, "mod_timeout") and not deja_envoye(g.id, "mod_timeout", apres.id):
                        auteur, raison = await audit_author(g, discord.AuditLogAction.member_update, apres.id)
                        e = base_embed("Timeout appliqué", mention_et_id(apres))
                        e.add_field(name=ui.champ("Jusqu'à"), value=f"<t:{int(apres.timed_out_until.timestamp())}:F>"[:1024], inline=False)
                        e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                        if raison:
                            e.add_field(name=ui.champ("Raison"), value=safe(raison)[:1024], inline=False)
                        e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                        await envoyer(g, "mod_timeout", e)
                else:
                    if est_actif(g.id, "mod_untimeout") and not deja_envoye(g.id, "mod_untimeout", apres.id):
                        auteur, raison = await audit_author(g, discord.AuditLogAction.member_update, apres.id)
                        e = base_embed("Timeout retiré", mention_et_id(apres))
                        e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                        e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                        await envoyer(g, "mod_untimeout", e)
            if est_actif(g.id, "member_update"):
                if avant.pending != apres.pending or avant.timed_out_until == apres.timed_out_until and (avant.display_avatar != apres.display_avatar):
                    if not deja_envoye(g.id, "member_update", apres.id):
                        e = base_embed("Infos membre mises à jour", mention_et_id(apres))
                        e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                        await envoyer(g, "member_update", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_user_update(self, avant: discord.User, apres: discord.User):
        try:
            if avant.name == apres.name and avant.discriminator == apres.discriminator:
                return
            for guild in self.bot.guilds:
                try:
                    if guild.get_member(apres.id) is None:
                        continue
                    if est_actif(guild.id, "member_username") and not deja_envoye(guild.id, "member_username", apres.id):
                        e = base_embed("Nom d'utilisateur modifié", mention_et_id(apres))
                        e.add_field(name=ui.champ("Avant"), value=safe(avant.name)[:1024], inline=False)
                        e.add_field(name=ui.champ("Après"), value=safe(apres.name)[:1024], inline=False)
                        e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                        await envoyer(guild, "member_username", e)
                except Exception:
                    continue
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        try:
            if message.guild is None or message.author.bot:
                return
            if est_salon_log(message.guild.id, message.channel.id):
                return
            if message.webhook_id and est_actif(message.guild.id, "msg_webhook"):
                if not deja_envoye(message.guild.id, "msg_webhook", message.id):
                    e = base_embed("Message webhook", f"Salon : {message.channel.mention}")
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(message.author)[:1024], inline=False)
                    if message.content:
                        e.add_field(name=ui.champ("Contenu"), value=safe(message.content)[:1024], inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(message.guild, "msg_webhook", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        try:
            if message.guild is None:
                return
            if est_salon_log(message.guild.id, getattr(message.channel, "id", None)):
                return
            if getattr(message.author, "bot", False) and message.author.id == (self.bot.user.id if self.bot.user else 0):
                return
            if est_actif(message.guild.id, "msg_delete") and not deja_envoye(message.guild.id, "msg_delete", message.id):
                e = base_embed("Message supprimé", f"Salon : {message.channel.mention} (`{message.channel.id}`)")
                try:
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(message.author)[:1024], inline=False)
                except Exception:
                    pass
                if message.content:
                    e.add_field(name=ui.champ("Contenu récupéré"), value=safe(message.content)[:1024], inline=False)
                else:
                    e.add_field(name=ui.champ("Contenu"), value="*indisponible (cache vide / intent manquant)*", inline=False)
                if message.attachments:
                    e.add_field(name=ui.champ("Pièces jointes"), value=str(len(message.attachments)) + " fichier(s) : " + ", ".join(a.filename for a in message.attachments[:5])[:1024], inline=False)
                e.add_field(name=ui.champ("Auteur de la suppression"), value="Auteur inconnu (Discord ne le fournit pas directement)", inline=False)
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(message.guild, "msg_delete", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_message_edit(self, avant: discord.Message, apres: discord.Message):
        try:
            if avant.guild is None or getattr(avant.author, "bot", False):
                return
            if est_salon_log(avant.guild.id, getattr(avant.channel, "id", None)):
                return
            if (avant.content or "") == (apres.content or ""):
                return
            if est_actif(avant.guild.id, "msg_edit") and not deja_envoye(avant.guild.id, "msg_edit", avant.id):
                e = base_embed("Message modifié", f"Salon : {avant.channel.mention} — [Aller au message]({apres.jump_url})")
                e.add_field(name=ui.champ("Auteur"), value=mention_et_id(avant.author)[:1024], inline=False)
                e.add_field(name=ui.champ("Avant"), value=safe(avant.content or "*vide*")[:1024], inline=False)
                e.add_field(name=ui.champ("Après"), value=safe(apres.content or "*vide*")[:1024], inline=False)
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(avant.guild, "msg_edit", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent):
        try:
            guild = self.bot.get_guild(payload.guild_id) if payload.guild_id else None
            if guild is None:
                return
            if est_salon_log(guild.id, payload.channel_id):
                return
            if est_actif(guild.id, "msg_bulk") and not deja_envoye(guild.id, "msg_bulk", f"{payload.channel_id}-{len(payload.message_ids)}-{int(time.time())//10}"):
                salon = guild.get_channel(payload.channel_id)
                e = base_embed("Suppression groupée détectée",
                               f"Salon : {salon.mention if salon else f'`{payload.channel_id}`'}\n"
                               f"**{len(payload.message_ids)} message(s)** supprimé(s) d'un coup.\n"
                               "-# Les contenus individuels ne sont plus récupérables après un purge.")
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(guild, "msg_bulk", e)
            if est_actif(guild.id, "mod_mybots_cmd"):
                auteur, _ = await audit_author(guild, discord.AuditLogAction.message_bulk_delete, payload.channel_id)
                salon = guild.get_channel(payload.channel_id)
                await log_mybot(guild, "mod_mybots_cmd", "Suppression groupée (/clear ?)",
                                f"{len(payload.message_ids)} message(s) dans {salon.mention if salon else payload.channel_id}.",
                                auteur=auteur, salon=salon if isinstance(salon, discord.TextChannel) else None)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        try:
            if est_actif(role.guild.id, "role_create") and not deja_envoye(role.guild.id, "role_create", role.id):
                auteur, raison = await audit_author(role.guild, discord.AuditLogAction.role_create, role.id)
                e = base_embed("Rôle créé", f"{role.mention} (`{role.id}`)")
                e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                if raison:
                    e.add_field(name=ui.champ("Raison"), value=safe(raison)[:1024], inline=False)
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(role.guild, "role_create", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        try:
            if est_actif(role.guild.id, "role_delete") and not deja_envoye(role.guild.id, "role_delete", role.id):
                auteur, raison = await audit_author(role.guild, discord.AuditLogAction.role_delete, role.id)
                e = base_embed("Rôle supprimé", f"**{safe(role.name)}** (`{role.id}`)")
                e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                if raison:
                    e.add_field(name=ui.champ("Raison"), value=safe(raison)[:1024], inline=False)
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(role.guild, "role_delete", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_guild_role_update(self, avant: discord.Role, apres: discord.Role):
        try:
            g = apres.guild
            veut_info = est_actif(g.id, "role_update")
            veut_perm = est_actif(g.id, "role_perm")
            if not veut_info and not veut_perm:
                return
            changements = []
            if avant.name != apres.name:
                changements.append(f"Nom : {safe(avant.name)} → {safe(apres.name)}")
            if avant.colour != apres.colour:
                changements.append(f"Couleur : {avant.colour} → {apres.colour}")
            if avant.hoist != apres.hoist:
                changements.append(f"Affiché séparément : {avant.hoist} → {apres.hoist}")
            if avant.mentionable != apres.mentionable:
                changements.append(f"Mentionnable : {avant.mentionable} → {apres.mentionable}")
            perm_change = avant.permissions.value != apres.permissions.value
            if perm_change:
                changements.append(f"Permissions : `{avant.permissions.value}` → `{apres.permissions.value}`")
            if not changements:
                return
            auteur, raison = await audit_author(g, discord.AuditLogAction.role_update, apres.id)
            desc = f"{apres.mention} (`{apres.id}`)\n" + "\n".join("• " + c for c in changements[:10])
            if veut_info and not deja_envoye(g.id, "role_update", f"{apres.id}-{hash(tuple(changements))}"):
                e = base_embed("Rôle modifié", desc[:4000])
                e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                if raison:
                    e.add_field(name=ui.champ("Raison"), value=safe(raison)[:1024], inline=False)
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(g, "role_update", e)
            if veut_perm and perm_change and not deja_envoye(g.id, "role_perm", f"{apres.id}-{apres.permissions.value}"):
                e2 = base_embed("Permissions de rôle modifiées", desc[:4000])
                e2.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                e2.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(g, "role_perm", e2)
        except Exception:
            traceback.print_exc()

    def _est_log_channel_obj(self, guild_id: int, ch) -> bool:
        try:
            return est_salon_log(guild_id, getattr(ch, "id", None))
        except Exception:
            return False

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        try:
            guild = channel.guild
            if self._est_log_channel_obj(guild.id, channel):
                return
            auteur, raison = await audit_author(guild, discord.AuditLogAction.channel_create, channel.id)
            if isinstance(channel, discord.CategoryChannel):
                if est_actif(guild.id, "category_create") and not deja_envoye(guild.id, "category_create", channel.id):
                    e = base_embed("Catégorie créée", f"**{safe(channel.name)}** (`{channel.id}`)")
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, "category_create", e)
            else:
                if est_actif(guild.id, "channel_create") and not deja_envoye(guild.id, "channel_create", channel.id):
                    e = base_embed("Salon créé", f"{channel.mention} (`{channel.id}`) — {type(channel).__name__}")
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, "channel_create", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        try:
            guild = channel.guild
            if self._est_log_channel_obj(guild.id, getattr(channel, "id", None)):
                print(f"[logs] salon de logs supprime manuellement : {getattr(channel, 'name', '?')} ({channel.id}) sur {guild.name} — reparation via /config Logs.")
                return
            auteur, raison = await audit_author(guild, discord.AuditLogAction.channel_delete, getattr(channel, "id", None))
            if isinstance(channel, discord.CategoryChannel):
                if est_actif(guild.id, "category_delete"):
                    e = base_embed("Catégorie supprimée", f"**{safe(getattr(channel, 'name', '?'))}** (`{getattr(channel, 'id', '?')}`)")
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, "category_delete", e)
            else:
                if est_actif(guild.id, "channel_delete"):
                    e = base_embed("Salon supprimé", f"**{safe(getattr(channel, 'name', '?'))}** (`{getattr(channel, 'id', '?')}`)")
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, "channel_delete", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_guild_channel_update(self, avant, apres):
        try:
            guild = apres.guild
            if self._est_log_channel_obj(guild.id, apres):
                return
            changements = []
            if getattr(avant, "name", None) != getattr(apres, "name", None):
                changements.append(f"Nom : {safe(avant.name)} → {safe(apres.name)}")
            if getattr(avant, "topic", None) != getattr(apres, "topic", None):
                changements.append("Sujet modifié.")
            if getattr(avant, "nsfw", None) != getattr(apres, "nsfw", None):
                changements.append(f"NSFW : {avant.nsfw} → {apres.nsfw}")
            if getattr(avant, "slowmode_delay", None) != getattr(apres, "slowmode_delay", None):
                changements.append(f"Slowmode : {avant.slowmode_delay}s → {apres.slowmode_delay}s")
            if getattr(avant, "bitrate", None) != getattr(apres, "bitrate", None):
                changements.append(f"Bitrate : {avant.bitrate} → {apres.bitrate}")
            if getattr(avant, "user_limit", None) != getattr(apres, "user_limit", None):
                changements.append(f"Limite : {avant.user_limit} → {apres.user_limit}")
            cat_av = getattr(avant, "category_id", None)
            cat_ap = getattr(apres, "category_id", None)
            deplace = cat_av != cat_ap
            try:
                perm_change = getattr(avant, "overwrites", None) != getattr(apres, "overwrites", None)
            except Exception:
                perm_change = False
            if perm_change and est_actif(guild.id, "channel_perm"):
                if not deja_envoye(guild.id, "channel_perm", f"{apres.id}-{int(time.time())//30}"):
                    auteur, _ = await audit_author(guild, discord.AuditLogAction.overwrite_update, apres.id)
                    e = base_embed("Permissions de salon modifiées", f"{apres.mention} (`{apres.id}`)")
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, "channel_perm", e)
            if deplace and est_actif(guild.id, "channel_move"):
                if not deja_envoye(guild.id, "channel_move", f"{apres.id}-{cat_ap}"):
                    e = base_embed("Salon déplacé", f"{apres.mention} (`{apres.id}`)")
                    e.add_field(name=ui.champ("Détail"), value=f"Catégorie : `{cat_av}` → `{cat_ap}`"[:1024], inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, "channel_move", e)
            if changements and (est_actif(guild.id, "channel_update") or est_actif(guild.id, "channel_settings")):
                auteur, _ = await audit_author(guild, discord.AuditLogAction.channel_update, apres.id)
                desc = f"{apres.mention} (`{apres.id}`)\n" + "\n".join("• " + c for c in changements[:10])
                if est_actif(guild.id, "channel_update") and not deja_envoye(guild.id, "channel_update", f"{apres.id}-{hash(tuple(changements))}"):
                    e = base_embed("Salon modifié", desc[:4000])
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, "channel_update", e)
                if est_actif(guild.id, "channel_settings") and not deja_envoye(guild.id, "channel_settings", f"{apres.id}-{hash(tuple(changements))}-s"):
                    e2 = base_embed("Réglages salon importants", desc[:4000])
                    e2.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(guild, "channel_settings", e2)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_guild_update(self, avant: discord.Guild, apres: discord.Guild):
        try:
            g = apres
            changements = []
            if avant.name != apres.name:
                changements.append(f"Nom : {safe(avant.name)} → {safe(apres.name)}")
            if avant.icon != apres.icon:
                changements.append("Icône modifiée.")
            if getattr(avant, "afk_channel", None) != getattr(apres, "afk_channel", None):
                changements.append("Salon AFK modifié.")
            if getattr(avant, "verification_level", None) != getattr(apres, "verification_level", None):
                changements.append(f"Vérification : {avant.verification_level} → {apres.verification_level}")
            if getattr(avant, "mfa_level", None) != getattr(apres, "mfa_level", None):
                changements.append(f"MFA : {avant.mfa_level} → {apres.mfa_level}")
            if getattr(avant, "explicit_content_filter", None) != getattr(apres, "explicit_content_filter", None):
                changements.append("Filtre de contenu modifié.")
            if getattr(avant, "preferred_locale", None) != getattr(apres, "preferred_locale", None):
                changements.append(f"Langue : {avant.preferred_locale} → {apres.preferred_locale}")
            if not changements:
                return
            auteur, _ = await audit_author(g, discord.AuditLogAction.guild_update, g.id)
            desc = "\n".join("• " + c for c in changements[:12])
            if avant.name != apres.name and est_actif(g.id, "guild_name"):
                if not deja_envoye(g.id, "guild_name", f"{g.id}-{apres.name}"):
                    e = base_embed("Nom du serveur modifié", desc[:4000])
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "guild_name", e)
            if avant.icon != apres.icon and est_actif(g.id, "guild_icon"):
                if not deja_envoye(g.id, "guild_icon", f"{g.id}-icon"):
                    e = base_embed("Icône du serveur modifiée", "L'icône a changé." + (f"\n{apres.icon.url}" if apres.icon else ""))
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "guild_icon", e)
            secu = any("Vérification" in c or "MFA" in c or "Filtre" in c for c in changements)
            if secu and est_actif(g.id, "guild_security"):
                if not deja_envoye(g.id, "guild_security", f"{g.id}-{hash(tuple(changements))}"):
                    e = base_embed("Sécurité modifiée", desc[:4000])
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "guild_security", e)
            if est_actif(g.id, "guild_settings"):
                if not deja_envoye(g.id, "guild_settings", f"{g.id}-{hash(tuple(changements))}-g"):
                    e = base_embed("Réglages serveur modifiés", desc[:4000])
                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "guild_settings", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel):
        guild = getattr(channel, "guild", None)
        if guild is None:
            return
        try:
            await asyncio.sleep(2)
            try:
                if guild.me and guild.me.guild_permissions.view_audit_log:
                    async for ent in guild.audit_logs(limit=3):
                        if ent.action == discord.AuditLogAction.webhook_create and est_actif(guild.id, "webhook_create"):
                            if (datetime.datetime.now(datetime.timezone.utc) - ent.created_at).total_seconds() < 15:
                                if not deja_envoye(guild.id, "webhook_create", f"{ent.id}"):
                                    e = base_embed("Webhook créé", f"Cible : `{getattr(ent.target, 'id', '?')}`")
                                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(ent.user)[:1024], inline=False)
                                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                                    await envoyer(guild, "webhook_create", e)
                                    break
                        if ent.action == discord.AuditLogAction.webhook_delete and est_actif(guild.id, "webhook_delete"):
                            if (datetime.datetime.now(datetime.timezone.utc) - ent.created_at).total_seconds() < 15:
                                if not deja_envoye(guild.id, "webhook_delete", f"{ent.id}"):
                                    e = base_embed("Webhook supprimé", f"Cible : `{getattr(ent.target, 'id', '?')}`")
                                    e.add_field(name=ui.champ("Auteur"), value=mention_et_id(ent.user)[:1024], inline=False)
                                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                                    await envoyer(guild, "webhook_delete", e)
                                    break
            except (discord.Forbidden, discord.HTTPException):
                pass
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite):
        try:
            g = invite.guild
            if g is None:
                return
            if est_actif(g.id, "invite_create") and not deja_envoye(g.id, "invite_create", invite.code):
                e = base_embed("Invitation créée", f"Code : `{invite.code}`\nSalon : {invite.channel.mention if invite.channel else '*?*'}")
                try:
                    e.add_field(name=ui.champ("Créée par"), value=mention_et_id(invite.inviter)[:1024] if invite.inviter else "Auteur inconnu", inline=False)
                except Exception:
                    pass
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(g, "invite_create", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite):
        try:
            g = invite.guild
            if g is None:
                return
            if est_actif(g.id, "invite_delete") and not deja_envoye(g.id, "invite_delete", invite.code):
                e = base_embed("Invitation supprimée", f"Code : `{invite.code}`")
                e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                await envoyer(g, "invite_delete", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, avant: discord.VoiceState, apres: discord.VoiceState):
        try:
            g = member.guild
            av_c = avant.channel.id if avant.channel else None
            ap_c = apres.channel.id if apres.channel else None
            if av_c == ap_c and avant.mute == apres.mute and avant.deaf == apres.deaf and avant.self_mute == apres.self_mute and avant.self_deaf == apres.self_deaf:
                return
            if av_c is None and ap_c is not None:
                if est_actif(g.id, "voice_join") and not deja_envoye(g.id, "voice_join", f"{member.id}-{ap_c}-{int(time.time())//5}"):
                    e = base_embed("Vocal : connexion", f"{mention_et_id(member)}\nSalon : {apres.channel.mention}")
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "voice_join", e)
            elif av_c is not None and ap_c is None:
                force = False
                auteur = None
                try:
                    a, _ = await audit_author(g, discord.AuditLogAction.member_disconnect, member.id, delai_s=8)
                    if a is not None:
                        force, auteur = True, a
                    else:
                        a2, _ = await audit_author(g, discord.AuditLogAction.member_move, member.id, delai_s=8)
                        if a2 is not None:
                            force, auteur = True, a2
                except Exception:
                    pass
                if force and est_actif(g.id, "voice_force"):
                    if not deja_envoye(g.id, "voice_force", f"{member.id}-{int(time.time())//10}"):
                        e = base_embed("Vocal : déconnexion forcée", mention_et_id(member))
                        e.add_field(name=ui.champ("Auteur"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                        e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                        await envoyer(g, "voice_force", e)
                if est_actif(g.id, "voice_leave") and not deja_envoye(g.id, "voice_leave", f"{member.id}-{av_c}-{int(time.time())//5}"):
                    e = base_embed("Vocal : déconnexion", f"{mention_et_id(member)}\nAncien salon : **{safe(avant.channel.name if avant.channel else '?')}**")
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "voice_leave", e)
            elif av_c is not None and ap_c is not None and av_c != ap_c:
                force = False
                auteur = None
                try:
                    a, _ = await audit_author(g, discord.AuditLogAction.member_move, member.id, delai_s=8)
                    if a is not None:
                        force, auteur = True, a
                except Exception:
                    pass
                if est_actif(g.id, "voice_move") and not deja_envoye(g.id, "voice_move", f"{member.id}-{av_c}-{ap_c}-{int(time.time())//5}"):
                    e = base_embed("Vocal : déplacement", f"{mention_et_id(member)}\n**{safe(avant.channel.name)}** → {apres.channel.mention}")
                    if force:
                        e.add_field(name=ui.champ("Forcé par"), value=mention_et_id(auteur)[:1024] if auteur else "Auteur inconnu", inline=False)
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "voice_move", e)
                if force and est_actif(g.id, "voice_force"):
                    if not deja_envoye(g.id, "voice_force", f"m-{member.id}-{int(time.time())//10}"):
                        e = base_embed("Vocal : déplacement forcé", f"{mention_et_id(member)} par {mention_et_id(auteur) if auteur else 'Auteur inconnu'}")
                        e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                        await envoyer(g, "voice_force", e)
            if (avant.mute != apres.mute or avant.self_mute != apres.self_mute) and est_actif(g.id, "voice_mute"):
                if not deja_envoye(g.id, "voice_mute", f"{member.id}-{int(time.time())//5}-m"):
                    etat = "coupé" if (apres.mute or apres.self_mute) else "activé"
                    e = base_embed("Vocal : micro", f"{mention_et_id(member)} — micro **{etat}** dans {apres.channel.mention if apres.channel else (avant.channel.mention if avant.channel else '*?*')}")
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "voice_mute", e)
            if (avant.deaf != apres.deaf or avant.self_deaf != apres.self_deaf) and est_actif(g.id, "voice_deaf"):
                if not deja_envoye(g.id, "voice_deaf", f"{member.id}-{int(time.time())//5}-d"):
                    etat = "coupé" if (apres.deaf or apres.self_deaf) else "activé"
                    e = base_embed("Vocal : casque", f"{mention_et_id(member)} — casque **{etat}**")
                    e.add_field(name=ui.champ("Date"), value=horodatage(), inline=False)
                    await envoyer(g, "voice_deaf", e)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entree: discord.AuditLogEntry):
        try:
            guild = entree.guild
            if guild is None:
                return
            if entree.action == discord.AuditLogAction.message_bulk_delete:
                return
            if entree.action in (discord.AuditLogAction.ban, discord.AuditLogAction.kick,
                                 discord.AuditLogAction.member_update):
                if est_actif(guild.id, "mod_mybots_cmd") and not deja_envoye(guild.id, "mod_mybots_cmd", f"{entree.id}"):
                    cible = getattr(entree, "target", None)
                    await log_mybot(guild, "mod_mybots_cmd", "Action de modération (audit)",
                                    f"Action : `{entree.action}`\nCible : {mention_et_id(cible) if cible else '*?*'}",
                                    cible=cible if isinstance(cible, (discord.Member, discord.User)) else None,
                                    auteur=entree.user, raison=getattr(entree, "reason", None))
        except Exception:
            traceback.print_exc()


async def setup(bot):
    await bot.add_cog(LogsCog(bot))
