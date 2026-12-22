## By j6hf - roles_tag.py
## Pas de betises avec mon bot

import discord
from discord.ext import commands

from core import ui
from core.stockage import tagroles_data, sauvegarder_json, TAGROLES_FILE

ROLES_MAX = 10


def _defaut_conf() -> dict:
    return {
        "actif": False,
        "tag": None,
        "roles_add": [],
        "roles_remove": [],
    }


def get_conf(guild_id: int) -> dict:
    conf = tagroles_data.setdefault(str(guild_id), {})
    if not isinstance(conf, dict):
        conf = {}
        tagroles_data[str(guild_id)] = conf
    for k, v in _defaut_conf().items():
        conf.setdefault(k, v)
    conf["roles_add"] = [r for r in (conf.get("roles_add") or []) if isinstance(r, int)][:ROLES_MAX]
    conf["roles_remove"] = [r for r in (conf.get("roles_remove") or []) if isinstance(r, int)][:ROLES_MAX]
    return conf


def sauvegarder():
    sauvegarder_json(TAGROLES_FILE, tagroles_data)


def tag_de(membre) -> str | None:
    try:
        pg = getattr(membre, "primary_guild", None)
        if pg is None or not getattr(pg, "tag", None):
            return None
        return str(pg.tag)
    except Exception:
        return None


def a_le_tag(membre, tag_conf: str) -> bool:
    t = tag_de(membre)
    return bool(t) and t.strip().casefold() == (tag_conf or "").strip().casefold()


def _role_gerable(guild, role, bot_top_position: int) -> bool:
    try:
        if role is None or role.is_default():
            return False
        if getattr(role, "managed", False):
            return False
        from cogs.permissions import get_role_owner
        rid = get_role_owner(guild.id)
        if rid and role.id == int(rid):
            return False
        return role.position < bot_top_position
    except Exception:
        return False


async def appliquer(membre, conf: dict | None = None) -> tuple:
    try:
        guild = membre.guild
    except Exception:
        return 0, 0, "erreur"
    if getattr(membre, "bot", False):
        return 0, 0, "bot"
    conf = conf if isinstance(conf, dict) else get_conf(guild.id)
    if not conf.get("actif") or not (conf.get("tag") or "").strip():
        return 0, 0, "inactif"
    if not a_le_tag(membre, conf["tag"]):
        return 0, 0, "sans-tag"
    try:
        moi = guild.get_member(guild.me.id) if getattr(guild, "me", None) else None
        if moi is None or not moi.guild_permissions.manage_roles:
            return 0, 0, "perms"
        top = moi.top_role.position
    except Exception:
        return 0, 0, "perms"
    possedes = {r.id for r in (getattr(membre, "roles", []) or [])}
    a_ajouter = []
    for rid in conf.get("roles_add", []):
        if rid in possedes:
            continue
        role = guild.get_role(int(rid))
        if _role_gerable(guild, role, top):
            a_ajouter.append(role)
    a_retirer = []
    for rid in conf.get("roles_remove", []):
        if rid not in possedes:
            continue
        role = guild.get_role(int(rid))
        if _role_gerable(guild, role, top):
            a_retirer.append(role)
    ajoutes, retires = 0, 0
    try:
        if a_ajouter:
            await membre.add_roles(*a_ajouter, reason="Tag de serveur détecté (MonBot)")
            ajoutes = len(a_ajouter)
        if a_retirer:
            await membre.remove_roles(*a_retirer, reason="Tag de serveur détecté (MonBot)")
            retires = len(a_retirer)
    except (discord.Forbidden, discord.HTTPException) as e:
        print(f"⚠️ Tag serveur : rôles impossibles pour {membre} : {e}")
    return ajoutes, retires, "ok"


async def verifier_serveur(guild) -> dict:
    res = {"ok": 0, "sans_tag": 0, "erreurs": 0}
    conf = get_conf(guild.id)
    for membre in list(getattr(guild, "members", []) or []):
        try:
            a, r, note = await appliquer(membre, conf)
            if note == "ok":
                res["ok"] += 1
            elif note == "sans-tag":
                res["sans_tag"] += 1
        except Exception:
            res["erreurs"] += 1
    return res


def _noms_roles(guild, ids: list) -> str:
    noms = []
    for rid in ids or []:
        try:
            role = guild.get_role(int(rid))
        except Exception:
            role = None
        noms.append(role.mention if role else f"`{rid}` (supprimé)")
    return ", ".join(noms) if noms else "*aucun*"


class TagModal(discord.ui.Modal, title="Tag de serveur à détecter"):
    def __init__(self, guild_id: int):
        super().__init__()
        self.guild_id = guild_id
        self.tag_input = discord.ui.TextInput(label="Tag à détecter (même externe)",
                                              default=get_conf(guild_id).get("tag") or "",
                                              required=True, max_length=20)
        self.add_item(self.tag_input)

    async def on_submit(self, interaction: discord.Interaction):
        conf = get_conf(self.guild_id)
        conf["tag"] = self.tag_input.value.strip() or None
        sauvegarder()
        v = TagMainView(interaction.guild)
        await interaction.response.edit_message(content="Tag enregistré.", embed=v.build_embed(), view=v)


class _RolesSelect(discord.ui.RoleSelect):
    def __init__(self, cle: str, placeholder: str, row: int):
        super().__init__(placeholder=placeholder, min_values=0, max_values=ROLES_MAX, row=row)
        self.cle = cle

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        conf = get_conf(interaction.guild.id)
        conf[self.cle] = [r.id for r in self.values][:ROLES_MAX]
        sauvegarder()
        v = TagMainView(interaction.guild)
        txt = "Liste mise à jour."
        if not self.values:
            txt = "Liste vidée."
        await interaction.response.edit_message(content=txt, embed=v.build_embed(), view=v)


class TagResetView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=60)
        self.guild = guild

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        tagroles_data[str(self.guild.id)] = _defaut_conf()
        sauvegarder()
        v = TagMainView(self.guild)
        await interaction.response.edit_message(
            content="Paramètres réinitialisés (rôles des membres intacts).",
            embed=v.build_embed(), view=v)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        v = TagMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class TagMainView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self._maj()
        self.add_item(_RolesSelect("roles_add", "Rôles à AJOUTER (max %d)" % ROLES_MAX, 1))
        self.add_item(_RolesSelect("roles_remove", "Rôles à RETIRER (max %d)" % ROLES_MAX, 2))

    def _maj(self):
        actif = get_conf(self.guild.id).get("actif", False)
        self.toggle.label = "Désactiver" if actif else "Activer"
        self.toggle.style = discord.ButtonStyle.red if actif else discord.ButtonStyle.green

    def build_embed(self):
        conf = get_conf(self.guild.id)
        soucis = []
        for rid in (conf.get("roles_add", []) + conf.get("roles_remove", [])):
            try:
                if self.guild.get_role(int(rid)) is None:
                    soucis.append(f"Rôle `{rid}` supprimé : resélectionne-le.")
                    break
            except Exception:
                soucis.append(f"Rôle `{rid}` invalide : resélectionne-le.")
                break
        try:
            moi = self.guild.me
            if moi is None or not moi.guild_permissions.manage_roles:
                soucis.append("Permission `Gérer les rôles` manquante pour le bot.")
        except Exception:
            pass
        lignes = [
            "**État :** %s" % ("Activé" if conf.get("actif") else "Désactivé"),
            "**Tag :** `%s`" % (conf.get("tag") or "*non défini*"),
            "**À ajouter :** %s" % _noms_roles(self.guild, conf.get("roles_add")),
            "**À retirer :** %s" % _noms_roles(self.guild, conf.get("roles_remove")),
            "",
            "-# Détection automatique du tag affiché par le membre, même s’il vient d’un autre serveur.",
            "-# Sans tag affiché ou si le membre ne correspond pas : aucun rôle n’est modifié.",
        ]
        for s in soucis:
            lignes.append("⚠️ %s" % s)
        return ui.embed("Configuration — Rôles par tag", "\n".join(lignes),
                        sous_titre="Panneau d'administration")

    @discord.ui.button(label="Activer", emoji=ui.icone("check"), row=0)
    async def toggle(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        conf = get_conf(self.guild.id)
        if not conf.get("actif") and not (conf.get("tag") or "").strip():
            await interaction.response.send_message(
                "Configure d'abord le **tag** (bouton Tag).", ephemeral=True)
            return
        conf["actif"] = not conf.get("actif", False)
        sauvegarder()
        self._maj()
        etat = "activé" if conf["actif"] else "désactivé"
        await interaction.response.edit_message(content=f"Système {etat}.",
                                                embed=self.build_embed(), view=self)

    @discord.ui.button(label="Tag", emoji=ui.icone("badge_check"), style=discord.ButtonStyle.blurple, row=0)
    async def tag(self, interaction, button):
        await interaction.response.send_modal(TagModal(self.guild.id))

    @discord.ui.button(label="Vérifier maintenant", emoji=ui.icone("check"),
                       style=discord.ButtonStyle.green, row=0)
    async def verifier(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        res = await verifier_serveur(self.guild)
        await interaction.followup.send(
            f"Vérification : {res['ok']} membre(s) traité(s), "
            f"{res['sans_tag']} sans le tag, {res['erreurs']} erreur(s).", ephemeral=True)

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=3)
    async def reset(self, interaction, button):
        await interaction.response.edit_message(
            content=None,
            embed=ui.embed("Réinitialiser les rôles par tag",
                           "Efface tag + listes (rôles des membres intacts). Confirmer ?",
                           sous_titre="Confirmation"),
            view=TagResetView(self.guild))

    @discord.ui.button(label="Fermer", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=3)
    async def fermer(self, interaction, button):
        try:
            await interaction.message.delete()
        except (discord.HTTPException, AttributeError):
            await interaction.response.defer()


async def config_tagroles(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
        return
    v = TagMainView(interaction.guild)
    await interaction.response.send_message(embed=ui.vignette_bot(interaction, v.build_embed()), view=v, ephemeral=True)


class TagRolesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_update(self, avant, apres):
        try:
            if getattr(avant, "guild", None) is None or getattr(apres, "guild", None) is None:
                return
            if tag_de(avant) == tag_de(apres):
                return
            conf = get_conf(apres.guild.id)
            if not conf.get("actif"):
                return
            await appliquer(apres, conf)
        except Exception:
            pass


async def setup(bot):
    await bot.add_cog(TagRolesCog(bot))

