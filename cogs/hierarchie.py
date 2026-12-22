## By j6hf - hierarchie.py
## Pas de betises avec mon bot

import discord

from core import ui
from core.stockage import hierarchie_data, sauvegarder_json, HIERARCHIE_FILE
from core.erreurs import message_erreur


async def _check_acces_hierarchie(interaction: discord.Interaction) -> bool:
    try:
        from cogs.permissions import acces_panneau
        ok, raison = acces_panneau(interaction, "config.hierarchie")
        if not ok:
            await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            return False
        return True
    except Exception:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return False
        return True


CHAMPS_MAX_PAR_PAGE = 20
CARACTERES_MAX_PAR_PAGE = 5200
MEMBRES_PAR_LIGNE = 4
CHUNK_MEMBRES = 950
ROLES_PAR_PAGE = 15
LONGUEUR_LABEL_BOUTON = 80
LONGUEUR_NOM_CHAMP = 256


def _defaut_conf() -> dict:
    return {
        "actif": False,
        "salon_id": None,
        "message_ids": [],
        "afficher_membres": True,
    }


def get_guild_data(guild_id: int) -> dict:
    data = hierarchie_data.setdefault(str(guild_id), {})
    if not isinstance(data, dict):
        data = {}
        hierarchie_data[str(guild_id)] = data
    conf = data.setdefault("config", {})
    if not isinstance(conf, dict):
        conf = {}
        data["config"] = conf
    for k, v in _defaut_conf().items():
        conf.setdefault(k, v)
    if not isinstance(data.get("grades"), dict):
        data["grades"] = {}
    return data


def get_conf(guild_id: int) -> dict:
    return get_guild_data(guild_id)["config"]


def get_grades(guild_id: int) -> dict:
    return get_guild_data(guild_id)["grades"]


def sauvegarder():
    sauvegarder_json(HIERARCHIE_FILE, hierarchie_data)


def afficher_membres(guild_id: int) -> bool:
    return bool(get_conf(guild_id).get("afficher_membres", True))


def role_est_grade_potentiel(role) -> bool:
    try:
        if role.is_default():
            return False
        if getattr(role, "managed", False):
            return False
        if getattr(role, "hoist", False):
            return True
        perms = getattr(role, "permissions", None)
        if perms is not None and (getattr(perms, "administrator", False)
                                  or getattr(perms, "manage_guild", False)
                                  or getattr(perms, "ban_members", False)
                                  or getattr(perms, "kick_members", False)):
            return True
        return False
    except Exception:
        return False


def detecter(guild) -> list:
    try:
        roles = [r for r in getattr(guild, "roles", []) or [] if not r.is_default()]
        return sorted(roles, key=lambda r: (getattr(r, "position", 0), r.id), reverse=True)
    except Exception:
        return []


def synchroniser(guild) -> dict:
    conf = get_conf(guild.id)
    grades = get_grades(guild.id)
    detectes = {r.id: r for r in detecter(guild)}
    ajoutes, retires, maj = 0, 0, 0
    vus = set()
    for rid, role in detectes.items():
        vus.add(str(rid))
        entree = grades.get(str(rid))
        if entree is None or not isinstance(entree, dict):
            grades[str(rid)] = {
                "inclus": role_est_grade_potentiel(role),
                "nom": getattr(role, "name", "?"),
                "position": getattr(role, "position", 0),
            }
            ajoutes += 1
        else:
            nom = getattr(role, "name", "?")
            pos = getattr(role, "position", 0)
            if entree.get("nom") != nom or entree.get("position") != pos:
                entree["nom"] = nom
                entree["position"] = pos
                maj += 1
    for rid in [k for k in grades if k not in vus]:
        grades.pop(rid, None)
        retires += 1
    conf.pop("ordre", None)
    conf["mode"] = "auto"
    sauvegarder()
    return {"ajoutes": ajoutes, "retires": retires, "maj": maj}


def grades_ordonnes(guild) -> list:
    grades = get_grades(guild.id)
    vus = set()
    inclus = []
    for rid, e in grades.items():
        if not isinstance(e, dict) or not e.get("inclus"):
            continue
        try:
            rid_int = int(rid)
        except (TypeError, ValueError):
            continue
        if rid_int in vus:
            continue
        try:
            if guild.get_role(rid_int) is None:
                continue
        except Exception:
            pass
        vus.add(rid_int)
        inclus.append((rid_int, e))
    inclus.sort(key=lambda t: (-(t[1].get("position", 0)), t[0]))
    return inclus


def membres_du_role(guild, role_id: int) -> list:
    try:
        role = guild.get_role(int(role_id))
        if role is None:
            return []
        return [m for m in (getattr(role, "members", []) or []) if not getattr(m, "bot", False)]
    except Exception:
        return []


def _mention_grade(guild, rid, entree) -> str:
    try:
        role = guild.get_role(int(rid))
    except Exception:
        role = None
    if role is not None:
        return role.mention
    return entree.get("nom") or f"`{rid}`"


def _lignes_membres(membres) -> list:
    lignes = []
    for i in range(0, len(membres), MEMBRES_PAR_LIGNE):
        lignes.append(" ".join(m.mention for m in membres[i:i + MEMBRES_PAR_LIGNE]))
    return lignes


def _chunks_membres(membres) -> list:
    chunks, courant = [], []
    for ligne in _lignes_membres(membres):
        if courant and len("\n".join(courant + [ligne])) > CHUNK_MEMBRES:
            chunks.append("\n".join(courant))
            courant = []
        courant.append(ligne)
    if courant:
        chunks.append("\n".join(courant))
    return chunks


def _champs_grade(guild, rid, entree, membres, afficher) -> list:
    mention = _mention_grade(guild, rid, entree)
    nb = len(membres)
    titre = f"{mention} · {nb} membre" + ("s" if nb > 1 else "")

    if not afficher:
        return [{"name": titre, "value": "—", "inline": True}]

    if nb == 0:
        return [{"name": titre, "value": "*Aucun membre.*", "inline": False}]

    champs = []
    for i, chunk in enumerate(_chunks_membres(membres)):
        nom = titre if i == 0 else f"{titre} (suite)"
        champs.append({"name": nom, "value": chunk, "inline": False})
    return champs


def construire_pages(guild) -> list:
    ordre = grades_ordonnes(guild)
    if not ordre:
        return [{"champs": [], "grades": 0, "personnes": 0}]

    afficher = afficher_membres(guild.id)
    champs = []
    personnes = set()
    for rid, entree in ordre:
        membres = membres_du_role(guild, rid)
        personnes.update(m.id for m in membres)
        champs.extend(_champs_grade(guild, rid, entree, membres, afficher))

    pages, page, n_champs, n_chars = [], [], 0, 0
    for champ in champs:
        taille = len(champ["name"]) + len(champ["value"])
        if page and (n_champs + 1 > CHAMPS_MAX_PAR_PAGE
                     or n_chars + taille > CARACTERES_MAX_PAR_PAGE):
            pages.append(page)
            page, n_champs, n_chars = [], 0, 0
        page.append(champ)
        n_champs += 1
        n_chars += taille
    if page:
        pages.append(page)

    return [{"champs": p, "grades": len(ordre), "personnes": len(personnes)} for p in pages]


def _appliquer_champs(embed: discord.Embed, champs: list):
    for champ in champs:
        embed.add_field(
            name=(champ["name"] or "")[:LONGUEUR_NOM_CHAMP],
            value=(champ["value"] or " ")[:1024],
            inline=bool(champ.get("inline", False)),
        )


def _pied_page(page: dict) -> str:
    return (f"{ui.SIGNATURE} · {page['personnes']} personne(s) · "
            f"{page['grades']} grade(s)")


def embed_page(guild, page: int = 0) -> discord.Embed:
    pages = construire_pages(guild)
    if not pages:
        pages = [{"champs": [], "grades": 0, "personnes": 0}]
    page = max(0, min(page, len(pages) - 1))
    p = pages[page]

    titre = "Hiérarchie du staff"
    if len(pages) > 1:
        titre += f" · page {page + 1}/{len(pages)}"
    description = "" if p["champs"] else "*Aucun grade sélectionné pour le moment.*"

    embed = ui.embed(titre, description, sous_titre="Classement du staff")
    _appliquer_champs(embed, p["champs"])
    embed.set_footer(text=_pied_page(p))
    return embed


async def _nettoyer_ancien_panel(guild, message_ids: list, nouveau_salon_id: int):
    for mid in (message_ids or [])[:1]:
        try:
            msg = await guild.fetch_message(int(mid))
        except Exception:
            continue
        try:
            if msg.channel.id == nouveau_salon_id:
                continue
        except Exception:
            continue
        try:
            await msg.delete()
        except Exception:
            pass


async def publier_ou_actualiser(guild) -> str:
    conf = get_conf(guild.id)
    salon = guild.get_channel(conf["salon_id"]) if conf.get("salon_id") else None
    if not isinstance(salon, discord.TextChannel):
        return "Salon invalide : choisis un salon textuel (sélecteur « Salon »)."
    try:
        perms = salon.permissions_for(guild.me) if guild.me else None
        if perms is not None and (not perms.send_messages or not perms.embed_links):
            return "Permissions insuffisantes dans ce salon."
    except Exception:
        pass
    embed = embed_page(guild, 0)
    existant = None
    for mid in (conf.get("message_ids") or [])[:1]:
        try:
            existant = await salon.fetch_message(int(mid))
            break
        except (discord.NotFound, discord.Forbidden, discord.HTTPException, ValueError, TypeError):
            continue
    try:
        if existant is not None:
            await existant.edit(embed=embed)
            conf["message_ids"] = [existant.id]
        else:
            msg = await salon.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            conf["message_ids"] = [msg.id]
        sauvegarder()
        return f"Panel à jour dans {salon.mention}."
    except (discord.Forbidden, discord.HTTPException) as e:
        return f"Échec de publication : `{message_erreur(e)}`"


class _SalonSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="Salon du panel de hiérarchie",
                         channel_types=[discord.ChannelType.text], row=3,
                         min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        if not await _check_acces_hierarchie(interaction):
            return
        guild = interaction.guild
        salon = self.values[0]
        if not isinstance(salon, discord.TextChannel):
            await interaction.response.send_message(
                "✕ Il faut un salon textuel.", ephemeral=True)
            return
        try:
            perms = salon.permissions_for(guild.me)
        except Exception:
            perms = None
        if perms is not None and (not perms.send_messages or not perms.embed_links):
            await interaction.response.send_message(
                "✕ Je n'ai pas les permissions d'envoyer des messages et des embeds "
                "dans ce salon.", ephemeral=True)
            return

        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return

        conf = get_conf(guild.id)
        anciens = list(conf.get("message_ids") or [])
        conf["salon_id"] = salon.id
        sauvegarder()

        await _nettoyer_ancien_panel(guild, anciens, salon.id)

        message = await publier_ou_actualiser(guild)

        v = HierarchieMainView(guild)
        try:
            await interaction.edit_original_response(content=None, embed=v.build_embed(0), view=v)
        except Exception:
            pass
        await interaction.followup.send(message, ephemeral=True)


class GradesView(discord.ui.View):
    ROLES_PAR_PAGE = ROLES_PAR_PAGE

    def __init__(self, guild: discord.Guild, page: int = 0):
        super().__init__(timeout=300)
        self.guild = guild
        self.page = page
        self._boutons = {}
        self._construire()


    def roles(self) -> list:
        return detecter(self.guild)

    def nb_pages(self) -> int:
        n = len(self.roles())
        return max(1, -(-n // self.ROLES_PAR_PAGE))

    def page_roles(self) -> list:
        roles = self.roles()
        debut = self.page * self.ROLES_PAR_PAGE
        return roles[debut:debut + self.ROLES_PAR_PAGE]

    def _maj_bouton_role(self, bouton, inclus: bool):
        bouton.style = discord.ButtonStyle.green if inclus else discord.ButtonStyle.secondary
        bouton.emoji = ui.icone("check") if inclus else ui.icone("cross")

    def _construire(self):
        self.clear_items()
        self._boutons = {}
        self.page = max(0, min(self.page, self.nb_pages() - 1))
        grades = get_grades(self.guild.id)

        for i, role in enumerate(self.page_roles()):
            inclus = bool((grades.get(str(role.id)) or {}).get("inclus"))
            bouton = discord.ui.Button(
                label=role.name[:LONGUEUR_LABEL_BOUTON] or f"Rôle {role.id}",
                style=discord.ButtonStyle.green if inclus else discord.ButtonStyle.secondary,
                emoji=ui.icone("check") if inclus else ui.icone("cross"),
                custom_id=f"hier:role:{role.id}",
                row=i // 5,
            )
            bouton.callback = self._callback_role(role.id)
            self.add_item(bouton)
            self._boutons[role.id] = bouton

        conf = get_conf(self.guild.id)
        aff = afficher_membres(self.guild.id)
        self.add_item(self._nav(
            "◀️", "hier:prec", self.page <= 0, self._page_precedente, row=3))
        self.add_item(self._nav(
            "▶️", "hier:suiv", self.page >= self.nb_pages() - 1, self._page_suivante, row=3))
        self.add_item(self._nav(
            "Tout inclure", "hier:tout", False, self._tout_inclure, row=3))
        self.add_item(self._nav(
            "Tout exclure", "hier:rien", False, self._tout_exclure, row=3))
        self.add_item(self._nav(
            "Membres : ON" if aff else "Membres : OFF",
            "hier:membres", False, self._basculer_membres, row=3))
        self.add_item(self._nav(
            "Actualiser", "hier:sync", False, self._actualiser, row=4))
        self.add_item(self._nav(
            "Retour", "hier:retour", False, self._retour, row=4))

    def _nav(self, label, custom_id, disabled, callback, row=3):
        bouton = discord.ui.Button(
            label=label, style=discord.ButtonStyle.secondary,
            custom_id=custom_id, disabled=disabled, row=row,
        )
        bouton.callback = callback
        return bouton

    def build_embed(self):
        grades = get_grades(self.guild.id)
        roles = self.roles()
        nb_inc = sum(1 for e in grades.values() if isinstance(e, dict) and e.get("inclus"))
        aff = "affichés" if afficher_membres(self.guild.id) else "masqués"

        inclus = [r for r in roles if (grades.get(str(r.id)) or {}).get("inclus")]
        noms, total = [], 0
        for role in inclus:
            if total + len(role.name) + 2 > 950:
                break
            noms.append(role.name)
            total += len(role.name) + 2
        reste = len(inclus) - len(noms)
        valeur = ", ".join(noms) if noms else "*Aucun*"
        if reste > 0:
            valeur += f" … (+{reste} autres)"

        description = (
            f"**{nb_inc}/{len(roles)}** grades inclus.\n\n"
            "Clique sur un rôle pour l'inclure, clique encore pour l'exclure. "
            "La sélection est conservée d'une page à l'autre."
        )
        embed = ui.embed(f"Grades · page {self.page + 1}/{self.nb_pages()}",
                         description, sous_titre="Panneau d'administration")
        embed.add_field(name=ui.champ("Grades inclus"), value=valeur, inline=False)
        embed.set_footer(text=f"{ui.SIGNATURE} · membres {aff} · {len(roles)} rôles détectés")
        return embed


    def _callback_role(self, rid: int):
        async def _cb(interaction):
            await self._basculer_role(interaction, rid)
        return _cb

    async def _basculer_role(self, interaction, rid: int):
        if not await _check_acces_hierarchie(interaction):
            return
        grades = get_grades(self.guild.id)
        entree = grades.get(str(rid))
        if not isinstance(entree, dict):
            await interaction.response.send_message("✕ Rôle introuvable.", ephemeral=True)
            return
        entree["inclus"] = not entree.get("inclus", False)
        sauvegarder()
        bouton = self._boutons.get(rid)
        if bouton is not None:
            self._maj_bouton_role(bouton, bool(entree.get("inclus")))
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def _tout_inclure(self, interaction):
        if not await _check_acces_hierarchie(interaction):
            return
        grades = get_grades(self.guild.id)
        for e in grades.values():
            if isinstance(e, dict):
                e["inclus"] = True
        sauvegarder()
        for rid, bouton in self._boutons.items():
            self._maj_bouton_role(bouton, True)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def _tout_exclure(self, interaction):
        if not await _check_acces_hierarchie(interaction):
            return
        grades = get_grades(self.guild.id)
        for e in grades.values():
            if isinstance(e, dict):
                e["inclus"] = False
        sauvegarder()
        for rid, bouton in self._boutons.items():
            self._maj_bouton_role(bouton, False)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def _basculer_membres(self, interaction):
        if not await _check_acces_hierarchie(interaction):
            return
        conf = get_conf(self.guild.id)
        conf["afficher_membres"] = not conf.get("afficher_membres", True)
        sauvegarder()
        self._construire()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def _page_precedente(self, interaction):
        if self.page <= 0:
            await interaction.response.defer(ephemeral=True)
            return
        v = GradesView(self.guild, self.page - 1)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)

    async def _page_suivante(self, interaction):
        if self.page + 1 >= self.nb_pages():
            await interaction.response.defer(ephemeral=True)
            return
        v = GradesView(self.guild, self.page + 1)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)

    async def _actualiser(self, interaction):
        if not await _check_acces_hierarchie(interaction):
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        res = synchroniser(self.guild)
        v = GradesView(self.guild, self.page)
        try:
            await interaction.edit_original_response(content=None, embed=v.build_embed(), view=v)
        except Exception:
            pass
        await interaction.followup.send(
            f"Rôles synchronisés : {res['ajoutes']} ajouté(s), {res['retires']} retiré(s), "
            f"{res['maj']} mis à jour.", ephemeral=True)

    async def _retour(self, interaction):
        v = HierarchieMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(0), view=v)


class ResetHierView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=60)
        self.guild = guild

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction, button):
        if not await _check_acces_hierarchie(interaction):
            return
        get_guild_data(self.guild.id)["config"] = _defaut_conf()
        get_guild_data(self.guild.id)["grades"] = {}
        sauvegarder()
        v = HierarchieMainView(self.guild)
        await interaction.response.edit_message(
            content="Configuration réinitialisée (rôles Discord intacts).",
            embed=v.build_embed(0), view=v)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        v = HierarchieMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(0), view=v)


class HierarchieMainView(discord.ui.View):
    def __init__(self, guild: discord.Guild, page: int = 0):
        super().__init__(timeout=300)
        self.guild = guild
        self.page = page
        self.add_item(_SalonSelect())
        self._maj()

    def _maj(self):
        conf = get_conf(self.guild.id)
        actif = conf.get("actif", False)
        self.toggle.label = "Désactiver" if actif else "Activer"
        self.toggle.style = discord.ButtonStyle.red if actif else discord.ButtonStyle.green
        aff = bool(conf.get("afficher_membres", True))
        self.membres.label = "Membres : ON" if aff else "Membres : OFF"
        self.membres.style = discord.ButtonStyle.green if aff else discord.ButtonStyle.secondary
        self.membres.emoji = ui.icone("check") if aff else ui.icone("cross")

    def build_embed(self, page: int | None = None):
        if page is not None:
            self.page = page
        pages = construire_pages(self.guild)
        if not pages:
            pages = [{"champs": [], "grades": 0, "personnes": 0}]
        self.page = max(0, min(self.page, len(pages) - 1))
        p = pages[self.page]

        conf = get_conf(self.guild.id)
        grades = get_grades(self.guild.id)
        nb_inc = sum(1 for e in grades.values() if isinstance(e, dict) and e.get("inclus"))
        salon = f"<#{conf['salon_id']}>" if conf.get("salon_id") else "*non défini*"
        deploye = "oui" if conf.get("message_ids") else "non"
        aff = "affichés" if conf.get("afficher_membres", True) else "masqués"

        titre = "Hiérarchie du staff"
        if len(pages) > 1:
            titre += f" · page {self.page + 1}/{len(pages)}"
        description = (
            f"**Statut :** {'Activé' if conf.get('actif') else 'Désactivé'} · "
            f"**Grades :** {nb_inc} · **Membres :** {aff} · "
            f"**Salon :** {salon} · **Déployé :** {deploye}"
        )

        embed = ui.embed(titre, description, sous_titre="Panneau d'administration")
        _appliquer_champs(embed, p["champs"])
        embed.set_footer(text=_pied_page(p))
        return embed

    @discord.ui.button(label="Activer", emoji=ui.icone("check"), row=0)
    async def toggle(self, interaction, button):
        if not await _check_acces_hierarchie(interaction):
            return
        conf = get_conf(self.guild.id)
        conf["actif"] = not conf.get("actif", False)
        sauvegarder()
        self._maj()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Actualiser la hiérarchie", emoji=ui.icone("check"),
                       style=discord.ButtonStyle.blurple, row=0)
    async def actualiser(self, interaction, button):
        if not await _check_acces_hierarchie(interaction):
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        res = synchroniser(self.guild)
        msg = (await publier_ou_actualiser(self.guild)
               if get_conf(self.guild.id).get("message_ids") else "Panel non déployé.")
        self.page = 0
        await interaction.followup.send(
            f"Hiérarchie recalculée : {res['ajoutes']} nouveau(x), {res['retires']} supprimé(s), "
            f"{res['maj']} mis à jour. {msg}", ephemeral=True)
        try:
            await interaction.edit_original_response(embed=self.build_embed(), view=self)
        except Exception:
            pass

    @discord.ui.button(label="Déployer", emoji=ui.icone("check"),
                       style=discord.ButtonStyle.green, row=0)
    async def deployer(self, interaction, button):
        if not await _check_acces_hierarchie(interaction):
            return
        conf = get_conf(self.guild.id)
        salon = self.guild.get_channel(conf["salon_id"]) if conf.get("salon_id") else None
        if not isinstance(salon, discord.TextChannel):
            await interaction.response.edit_message(
                content="Choisis d'abord un **salon** (sélecteur ci-dessous).",
                embed=self.build_embed(0), view=self)
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        msg = await publier_ou_actualiser(self.guild)
        await interaction.followup.send(msg, ephemeral=True)

    @discord.ui.button(label="Grades", emoji=ui.icone("badge_check"),
                       style=discord.ButtonStyle.secondary, row=1)
    async def grades(self, interaction, button):
        if not await _check_acces_hierarchie(interaction):
            return
        synchroniser(self.guild)
        v = GradesView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)

    @discord.ui.button(label="Membres : ON", emoji=ui.icone("check"),
                       style=discord.ButtonStyle.green, row=1)
    async def membres(self, interaction, button):
        if not await _check_acces_hierarchie(interaction):
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        conf = get_conf(self.guild.id)
        conf["afficher_membres"] = not conf.get("afficher_membres", True)
        sauvegarder()
        self._maj()
        if conf.get("message_ids"):
            await publier_ou_actualiser(self.guild)
        try:
            await interaction.edit_original_response(embed=self.build_embed(), view=self)
        except Exception:
            pass

    @discord.ui.button(label="◀️", style=discord.ButtonStyle.secondary, row=2)
    async def page_prec(self, interaction, button):
        if self.page > 0:
            await interaction.response.edit_message(embed=self.build_embed(self.page - 1), view=self)
        else:
            await interaction.response.defer(ephemeral=True)

    @discord.ui.button(label="▶️", style=discord.ButtonStyle.secondary, row=2)
    async def page_suiv(self, interaction, button):
        if self.page + 1 < len(construire_pages(self.guild)):
            await interaction.response.edit_message(embed=self.build_embed(self.page + 1), view=self)
        else:
            await interaction.response.defer(ephemeral=True)

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"),
                       style=discord.ButtonStyle.red, row=2)
    async def reset(self, interaction, button):
        await interaction.response.edit_message(
            content=None,
            embed=ui.embed("Réinitialiser la hiérarchie",
                           "Efface la configuration (rôles Discord intacts, autres systèmes intacts). Confirmer ?",
                           sous_titre="Confirmation"),
            view=ResetHierView(self.guild))


async def config_hierarchie(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    if not await _check_acces_hierarchie(interaction):
        return
    synchroniser(interaction.guild)
    v = HierarchieMainView(interaction.guild)
    await interaction.response.send_message(embed=ui.vignette_bot(interaction, v.build_embed(0)), view=v, ephemeral=True)


async def setup(bot):
    return

