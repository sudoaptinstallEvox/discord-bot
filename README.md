# MonBot

Bot Discord tout-en-un avec un dashboard web. Python, discord.py et aiohttp, pas de framework front.

Par **j6hf**. Pas de bêtises avec mon bot.

## Ce qu'il fait

- **Communauté** : arrivées et départs avec bannière, rôles automatiques, niveaux, économie, magasin, giveaways, suggestions, avis
- **Modération** : warn, mute, kick, ban, automod, anti-raid, anti-nuke, captcha à l'entrée, honeypot
- **Gestion** : tickets, règlement, logs, commandes perso, embeds, webhooks, alertes YouTube et Twitch, sauvegardes de serveur
- **Premium** : attribué à un compte, à activer sur 3 serveurs max
- **Dashboard** : connexion Discord, français et anglais, thème clair ou sombre

## Installation

Il faut Python 3.11 ou plus.

```bash
git clone <url-du-repo>
cd <dossier>
pip install -r requirements.txt
cp .env.example .env
python main.py
```

Avant de lancer :

1. Crée une application sur le [portail développeur Discord](https://discord.com/developers/applications).
2. Dans **Bot**, active les intents **Presence**, **Server Members** et **Message Content**.
3. Mets le token dans `TOKEN`, dans le fichier `.env`.
4. Mets ton ID Discord dans `config/founder_config.json`, sinon personne n'est owner :

```json
{ "userid": ["TON_ID"] }
```

Ne mets jamais ton `.env` en ligne. Si ton token fuite, régénère-le tout de suite.

## Dashboard

Remplis `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET` et `DASHBOARD_PUBLIC_URL`. Dans **OAuth2** sur le portail, ajoute cette URL de redirection :

```
https://ton-domaine.fr/oauth/callback
```

En local, `DASHBOARD_PUBLIC_URL=http://localhost:26211` marche aussi.

## Config

| Où | Quoi |
| --- | --- |
| `.env` | tokens, port, MongoDB, Twitch, IDs des salons de logs |
| `config/founder_config.json` | les owners du bot |
| `config/status.json` | statuts du bot, serveur et lien de support |
| `config/embed_config.json` | couleurs et footer des embeds |
| `config/avis.json` | webhook qui reçoit les avis |
| `config/bot.json` | bot public ou privé, maintenance |

Sans `MONGODB_URI`, tout est stocké en local dans `save/`.

## Mettre ton nom et tes images

Le nom par défaut est `MonBot`. Pour le changer partout :

```bash
python scripts/renommer.py "Nom de ton bot"
```

Les images fournies sont **temporaires**, remplace-les en gardant les mêmes noms :

| Fichier | Taille |
| --- | --- |
| `assets/brand/logo.png` | 512 x 512 |
| `assets/brand/logo.svg` et `favicon.svg` | carré |
| `assets/banners/giveaway.png` | 1600 x 600 |
| `assets/icons/pack/*.png` | 128 x 128 |

Pour envoyer les icônes à ton bot, avec `TOKEN` défini :

```bash
python scripts/televerser_icones.py
```

Tant que c'est pas fait, le bot utilise les emojis normaux.

À changer aussi avant de mettre en ligne :

- le lien `https://discord.gg/ton-serveur`
- les textes entre crochets dans `dashboard/js/legal.js` et `docs/`
- le prix du Premium, si tu t'en sers

## Commandes

`/help` affiche tout. Les principales :

- `/reglages` : configurer le bot depuis Discord
- `/permissions` et `/whitelist` : qui peut faire quoi
- `/ban` `/kick` `/mute` `/warn` `/clear` `/lock`
- `/giveaway` `/profil` `/classement` `/magasin`
- `/backup` : sauvegarder ou restaurer un serveur
- `/activer-premium` : activer le Premium sur le serveur

Les commandes owner commencent par `=`.

## Manager Bot (optionnel)

Un deuxième bot pour gérer le Premium et la blacklist. Copie `Manager Bot/log/bot.example.json` en `bot.json`, remplis les IDs et mets `MANAGER_BOT_TOKEN` dans le `.env`. Sans token, il ne se lance pas.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Licence

Tu peux utiliser, modifier et partager le bot gratuitement, en gardant les crédits. Pas de revente du code sans mon accord écrit. Vendre un Premium sur ton propre bot est autorisé. Le détail est dans [LICENSE](LICENSE).
