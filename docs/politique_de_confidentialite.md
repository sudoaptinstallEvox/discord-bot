# Politique de confidentialité — MonBot

**Mise à jour : 6 décembre 2026**

Cette politique explique quelles informations MonBot utilise, dans quel but et comment demander leur accès ou leur suppression. Elle concerne le bot Discord et, lorsqu’il est activé, son service de connexion au tableau de bord.

Le service est exploité par **[ton nom ou pseudo]**. Pour toute demande liée aux données, tu peux contacter l’équipe sur le [serveur d’assistance MonBot](https://discord.gg/ton-serveur). MonBot ne vend pas les données et ne les utilise pas pour de la publicité ou l’entraînement de modèles d’intelligence artificielle.

## Données utilisées

Les données dépendent des fonctions activées sur chaque serveur. Elles peuvent comprendre :

| Fonction | Données susceptibles d’être enregistrées |
|---|---|
| Réglages du serveur | Identifiants du serveur, des salons et des rôles, ainsi que les options configurées par ses administrateurs |
| Membres et activité | Identifiants Discord, niveaux et expérience, invitations, présence ou temps de service, absences, évaluations et participations à des événements |
| Modération et sécurité | Identifiants concernés, actions effectuées, alertes, paramètres de protection, liste blanche et éléments nécessaires au suivi des abus |
| Tickets et demandes | Métadonnées telles que l’auteur, l’état, la priorité et l’assignation. Les conversations restent dans les salons Discord créés pour ces tickets |
| Sauvegardes | Structure du serveur. Si l’administrateur active la sauvegarde des messages, les messages inclus dans cette sauvegarde sont aussi enregistrés |
| Premium et mesures anti-abus globales | Identifiant du compte, dates d’attribution et d’expiration du Premium, ou identifiant et motif d’une mesure de sécurité |
| Captcha anti-double compte (optionnel par serveur) | Empreinte HMAC de l’adresse IP et identifiant Discord associé, conservés au maximum 30 jours pour comparer les validations du même serveur; l’adresse IP brute n’est pas enregistrée |
| Journal technique | Jusqu’à 300 entrées récentes indiquant notamment le serveur, l’auteur d’une action, l’heure, le résultat et un détail technique |

Discord fournit les identifiants, noms, avatars et autres informations nécessaires aux fonctions utilisées. MonBot traite le contenu des messages pendant leur réception pour les fonctions demandées (par exemple les filtres de modération). Le contenu n’est conservé dans les données du bot que lorsqu’une fonction de sauvegarde explicitement activée l’enregistre. Les messages et contenus publiés dans Discord restent également soumis aux règles et aux durées de conservation de Discord.

## Tableau de bord et cookies

Si la connexion au tableau de bord est activée, l’authentification Discord fournit l’identifiant du compte, son nom affiché, son avatar et la liste des serveurs autorisés. Le service utilise ces informations pour montrer les serveurs et réglages auxquels le compte peut accéder. Les jetons OAuth ne sont pas conservés dans le fichier de session.

Le tableau de bord utilise des cookies nécessaires à son fonctionnement : `monbot_session` (session, jusqu’à 30 jours), `monbot_oauth_state` (protection de la connexion, 10 minutes) et `monbot_language` (langue choisie, jusqu’à un an). Aucun outil d’analyse d’audience ou de publicité n’est actuellement configuré.

## Utilisation, stockage et destinataires

Les données servent à fournir les fonctions activées par les administrateurs, enregistrer leurs réglages, appliquer les protections demandées, assurer le fonctionnement du bot et limiter les abus. Les informations de connexion et la liste des serveurs autorisés servent à sécuriser et afficher la session du tableau de bord.

Lorsqu’un administrateur active l’anti-double compte dans le module Captcha, le service reçoit l’adresse IP nécessaire à la connexion et la transforme en empreinte HMAC à l’aide du secret OAuth du service. L’adresse IP brute n’est pas conservée. L’empreinte est limitée au serveur concerné, associée à l’identifiant Discord vérifié et expirée après 30 jours; elle est aussi supprimée lorsque l’option est désactivée. Une correspondance empêche l’attribution automatique des rôles et demande une vérification par l’équipe. Elle ne déclenche pas de bannissement automatique. Le proxy réseau et l’hébergeur peuvent traiter l’adresse IP dans leurs journaux techniques.

Les informations nécessaires aux fonctions demandées sont traitées pour fournir le service et appliquer les réglages du serveur. Les données de sécurité servent à protéger le bot, ses utilisateurs et les serveurs concernés. Lorsqu’une fonction ou une règle applicable exige un consentement, celui-ci doit être obtenu avant son activation.

Les données propres à un serveur sont conservées dans MongoDB Atlas lorsque la connexion correspondante est configurée. Sinon, elles sont conservées dans le stockage local de l’application. Les données globales de gestion, notamment les entrées Premium et de sécurité, sont enregistrées localement. Discord traite les données nécessaires aux échanges avec ses services. L’hébergeur du bot et, si utilisé, MongoDB Atlas peuvent héberger les données dans le cadre technique nécessaire à leur service.

MonBot ne chiffre pas lui-même les fichiers de données. Les empreintes HMAC du captcha sont des pseudonymes à clé, pas des adresses IP chiffrées réversibles; leur protection repose aussi sur les accès au système qui héberge le bot et, le cas échéant, aux identifiants d’accès MongoDB. Les secrets de connexion ne doivent pas être publiés.

## Durées de conservation

- Les réglages et données d’un serveur restent dans son stockage tant qu’ils ne sont pas supprimés. Quand le bot quitte le serveur, les données peuvent être conservées pour permettre leur restauration s’il est réinvité; son départ ne déclenche pas automatiquement leur effacement.
- Les sauvegardes restent conservées avec les données du serveur jusqu’à leur suppression par l’administrateur ou par une opération d’effacement.
- Le journal technique est limité à ses 300 entrées les plus récentes.
- Les empreintes anti-double compte expirent après 30 jours et sont purgées au démarrage puis toutes les heures; elles sont également retirées lorsque l’option est désactivée.
- Les sessions du tableau de bord expirent au plus tard après 30 jours. L’état temporaire de connexion expire après 10 minutes; le cookie de langue peut durer jusqu’à un an.
- Un statut Premium individuel dure 30 jours à compter de son attribution, sauf retrait anticipé. Les entrées de sécurité globales restent enregistrées jusqu’à leur retrait par l’équipe.

Les copies de sauvegarde et les délais techniques de suppression peuvent entraîner un court délai avant qu’un effacement soit répercuté dans tous les supports concernés.

## Accès, export et suppression

Dans un serveur où MonBot est présent, la commande `/confidentialite` permet de consulter les catégories de données prises en charge, d’en demander un export JSON privé et de supprimer les données associées au compte dans ce serveur. La suppression des données complètes d’un serveur peut être lancée par son propriétaire avec `/resetsave`.

Une suppression sur plusieurs serveurs nécessite l’intervention de l’équipe. Fais ta demande sur le [serveur d’assistance](https://discord.gg/ton-serveur) et indique les serveurs concernés. L’équipe peut demander des informations raisonnables pour vérifier la demande.

Les données nécessaires à la sécurité, notamment une entrée de blacklist ou un historique de mesure, ne sont pas effacées par les outils d’effacement ordinaires. Elles peuvent être conservées pour prévenir le contournement de mesures. Une contestation ou une demande de vérification peut être adressée à l’équipe sur le serveur d’assistance.

Les demandes de correction ou les questions sur les données peuvent également être adressées sur ce serveur. Pour les données de compte Discord, tu peux aussi modifier les informations de ton compte auprès de Discord.

Selon ta situation et les règles applicables, tu peux aussi demander la limitation de certains traitements, t’y opposer ou exercer tes autres droits auprès du responsable. Tu peux déposer une réclamation auprès de l’autorité de protection des données compétente dans ton pays; en France, il s’agit de la CNIL.

## Modifications

Cette politique peut être mise à jour si les fonctions ou leur fonctionnement changent. La date en tête du document indique sa dernière mise à jour. La version disponible dans le projet et distribuée par MonBot est la version de référence.
