// By j6hf - legal.js
// Pas de betises avec mon bot

(() => {
  const content = {
    fr: {
      notice: {
        title: "Mentions légales", warning: "",
        sections: [
          ["Éditeur", "MonBot est exploité par [ton nom ou pseudo]."],
          ["Contact", "Pour joindre l’équipe, utilise le serveur d’assistance officiel : https://discord.gg/ton-serveur."],
          ["Hébergement", "Le bot est actuellement hébergé par [ton hébergeur]. Le site est servi par le même service web que le bot."],
        ],
      },
      privacy: {
        title: "Politique de confidentialité", warning: "",
        sections: [
          ["Responsable et contact", "Le service est exploité par [ton nom ou pseudo]. Pour toute demande concernant tes données, contacte l’équipe sur le serveur d’assistance : https://discord.gg/ton-serveur."],
          ["Données utilisées", "Selon les fonctions activées, MonBot traite des identifiants Discord, réglages de serveur, données de niveaux, invitations, activité, tickets, événements, sécurité et modération. Les sauvegardes incluent la structure du serveur."],
          ["Tableau de bord", "La connexion Discord fournit l’identifiant du compte, le nom affiché, l’avatar et les serveurs autorisés. Les jetons OAuth ne sont pas conservés dans le fichier de session. Les sessions du tableau de bord expirent au plus tard après 30 jours."],
          ["Stockage et prestataires", "Les données de serveur sont stockées dans MongoDB Atlas si celui-ci est configuré, sinon dans le stockage local de l’application. Les données globales Premium et de sécurité sont conservées localement. Discord et, selon la configuration, MongoDB Atlas et l’hébergeur traitent les données nécessaires à leur service."],
          ["Cookies et mesure d’audience", "Les cookies nécessaires sont monbot_session (jusqu’à 30 jours), monbot_oauth_state (10 minutes) et monbot_language (jusqu’à un an). Aucun outil d’analyse d’audience ou de publicité n’est actuellement configuré."],
          ["Captcha et anti-double compte", "Lorsque l’administrateur d’un serveur active l’anti-double compte, l’adresse IP transmise lors de la validation est transformée en empreinte HMAC avec une clé détenue par le service. L’adresse IP brute n’est pas enregistrée. L’empreinte et l’identifiant Discord associé sont limités à ce serveur et supprimés après 30 jours, ou lorsque l’option est désactivée. Une correspondance bloque la validation automatique et demande un examen par l’équipe; aucun bannissement automatique n’est appliqué. L’hébergeur et le proxy réseau peuvent traiter l’adresse IP pour fournir la connexion."],
          ["Conservation et suppression", "Les données d’un serveur ne sont pas effacées automatiquement quand le bot le quitte. /confidentialite permet l’export privé et la suppression des données personnelles prises en charge sur le serveur courant. Le propriétaire du serveur peut utiliser /resetsave pour effacer les données du serveur. Pour une demande globale, contacte l’équipe. Les mesures de sécurité globales peuvent être conservées pour éviter leur contournement."],
          ["Droits et réclamation", "Tu peux demander l’accès, la rectification, l’effacement ou la limitation des traitements et exercer les autres droits applicables à ta situation. Tu peux aussi saisir l’autorité de protection des données compétente dans ton pays; en France, il s’agit de la CNIL."],
          ["Utilisation des données", "Les données ne sont ni vendues ni utilisées pour la publicité ou l’entraînement de modèles d’intelligence artificielle. Les détails figurent dans la Politique de confidentialité complète distribuée par le bot."],
        ],
      },
      terms: {
        title: "Conditions d’utilisation", warning: "",
        sections: [
          ["Utilisation", "L’ajout et l’utilisation de MonBot impliquent le respect de ces conditions ainsi que des règles de Discord. La commande /help présente les commandes disponibles."],
          ["Responsabilité des administrateurs", "Les administrateurs choisissent les fonctions, règlent les permissions et décident où les journaux ou tickets sont publiés. Ils restent responsables de leur configuration et de leurs décisions de modération."],
          ["Sécurité et modération globale", "L’équipe peut limiter l’accès en cas d’abus ou de risque pour le service. Une personne sur la blacklist globale peut être bannie des serveurs MonBot, sauf le serveur d’assistance où elle peut demander un réexamen. Les administrateurs des serveurs concernés doivent lever les bannissements déjà appliqués."],
          ["Premium et paiements", "Le Premium individuel est attribué manuellement pour 30 jours, sans renouvellement automatique. Il couvre jusqu’à 3 serveurs. Retirer un serveur de la liste, possible 24 heures après son activation, supprime définitivement ses options Premium. Le tarif indiqué est de 4,99 € pour 30 jours. Aucun paiement ne se fait depuis le bot ou le panel : contacte l’équipe sur le serveur d’assistance pour convenir du règlement et de l’activation. N’envoie pas de coordonnées bancaires dans Discord."],
          ["Disponibilité et fin d’utilisation", "Le service peut être modifié, suspendu ou interrompu pour des raisons techniques ou de sécurité. Le propriétaire d’un serveur peut retirer le bot à tout moment. Les données peuvent rester stockées après son départ jusqu’à leur suppression."],
          ["Données et contact", "Les demandes concernant les données et leur suppression sont décrites dans la Politique de confidentialité. Contacte l’équipe sur le serveur officiel : https://discord.gg/ton-serveur."],
        ],
      },
      cookies: {
        title: "Politique relative aux cookies", warning: "",
        sections: [
          ["Cookies nécessaires", "monbot_session conserve la session de connexion jusqu’à 30 jours. monbot_oauth_state protège la connexion Discord pendant 10 minutes. monbot_language mémorise la langue jusqu’à un an."],
          ["Protection", "Les cookies sont marqués HttpOnly et SameSite=Lax. Secure est activé lorsque le site est servi en HTTPS. Ils ne servent pas au suivi publicitaire."],
          ["Bandeau", "Le bandeau décrit les cookies nécessaires. Le choix de le masquer est conservé dans le stockage local du navigateur jusqu’à ce qu’il soit effacé ou que les préférences soient réinitialisées."],
          ["Contrôle", "Tu peux supprimer ou bloquer les cookies dans les réglages de ton navigateur. La connexion ou la mémorisation de la langue peut alors ne plus fonctionner."],
        ],
      },
    },
    en: {
      notice: {
        title: "Legal notice", warning: "",
        sections: [
          ["Publisher", "MonBot is operated by [ton nom ou pseudo]."],
          ["Contact", "Contact the team through the official support server: https://discord.gg/ton-serveur."],
          ["Hosting", "The bot is currently hosted by [ton hébergeur]. The site is served by the same web service as the bot."],
        ],
      },
      privacy: {
        title: "Privacy policy", warning: "",
        sections: [
          ["Controller and contact", "The service is operated by [ton nom ou pseudo]. For data requests, contact the team on the support server: https://discord.gg/ton-serveur."],
          ["Data used", "Depending on enabled features, MonBot processes Discord IDs, server settings, level data, invitations, activity, tickets, events, security and moderation records. Backups include the server structure."],
          ["Dashboard", "Discord sign-in provides the account ID, display name, avatar and authorized servers. OAuth tokens are not stored in the session file. Dashboard sessions expire within 30 days."],
          ["Storage and providers", "Server data is stored in MongoDB Atlas when configured, otherwise in the application’s local storage. Global Premium and security records are stored locally. Discord and, depending on configuration, MongoDB Atlas and the hosting provider process data needed to provide their services."],
          ["Cookies and analytics", "Necessary cookies are monbot_session (up to 30 days), monbot_oauth_state (10 minutes) and monbot_language (up to one year). No analytics or advertising tool is currently configured."],
          ["Captcha and duplicate-account checks", "When a server administrator enables duplicate-account checks, the IP address received during verification is converted into an HMAC fingerprint using a service-held key. The raw IP address is not stored. The fingerprint and associated Discord ID are scoped to that server and deleted after 30 days, or when the option is disabled. A match blocks automatic verification and requires staff review; it does not trigger an automatic ban. The hosting provider and network proxy may process the IP address to provide connectivity."],
          ["Retention and deletion", "Server data is not automatically deleted when the bot leaves. /confidentialite provides a private export and deletion of supported personal data on the current server. The server owner can use /resetsave to erase the server’s bot data. Contact the team for a global request. Global security records may be kept to prevent circumvention."],
          ["Rights and complaints", "You may request access, correction, erasure or restriction of processing, and exercise other rights that apply to your situation. You may also contact the data protection authority in your country; in France, this is the CNIL."],
          ["Use of data", "Data is not sold or used for advertising or training AI models. Further details are in the full Privacy Policy provided by the bot."],
        ],
      },
      terms: {
        title: "Terms of use", warning: "",
        sections: [
          ["Using the service", "Adding or using MonBot means you agree to these terms and Discord’s rules. The /help command lists available commands."],
          ["Server administrators", "Administrators choose features, set permissions and decide where logs and tickets are posted. They remain responsible for their configuration and moderation decisions."],
          ["Security and global moderation", "The team may restrict access in response to abuse or risks to the service. A person on the global blacklist may be banned from MonBot servers, except the support server where they can request a review. Server administrators must lift bans already applied on their servers."],
          ["Premium and payment", "Individual Premium is granted manually for 30 days, with no automatic renewal. It covers up to 3 servers. Removing a server from the list, possible 24 hours after activation, permanently deletes its Premium options. The listed price is €4.99 for 30 days. Payment is not handled by the bot or dashboard: contact the team through the support server to arrange payment and activation. Do not send payment card details through Discord."],
          ["Availability and ending use", "The service may be changed, suspended or interrupted for technical or security reasons. A server owner may remove the bot at any time. Data may remain stored after the bot leaves until it is deleted."],
          ["Data and contact", "Requests about data and deletion are described in the Privacy Policy. Contact the team through the official server: https://discord.gg/ton-serveur."],
        ],
      },
      cookies: {
        title: "Cookie policy", warning: "",
        sections: [
          ["Necessary cookies", "monbot_session keeps the sign-in session for up to 30 days. monbot_oauth_state protects Discord sign-in for 10 minutes. monbot_language remembers the selected language for up to one year."],
          ["Protection", "Cookies use HttpOnly and SameSite=Lax. Secure is enabled when the site uses HTTPS. They are not used for advertising tracking."],
          ["Notice", "The notice explains necessary cookies. Dismissing it is stored in the browser’s local storage until it is cleared or preferences are reset."],
          ["Control", "You can delete or block cookies in your browser settings. Sign-in or language preferences may then stop working."],
        ],
      },
    },
  };

  const language = window.SiteI18n?.language || "fr";
  const page = location.pathname.split("/").filter(Boolean).pop();
  const documentContent = content[language]?.[page] || content.en[page];
  if (!documentContent) return;

  document.querySelectorAll(".legal-nav a[data-legal-link]").forEach((link) => {
    if (link.dataset.legalLink === page) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });

  document.querySelector("#legal-title").textContent = documentContent.title;
  document.title = `${documentContent.title} — MonBot`;
  document.querySelector("#legal-updated").textContent =
    language === "fr" ? "Dernière mise à jour : 6 décembre 2026" : "Last updated: 6 December 2026";
  const warning = document.querySelector("#legal-draft-warning");
  warning.textContent = documentContent.warning;
  warning.classList.toggle("hidden", !documentContent.warning);
  const target = document.querySelector("#legal-content");
  target.replaceChildren();
  for (const [headingText, paragraphText] of documentContent.sections) {
    const section = document.createElement("section");
    const heading = document.createElement("h2");
    heading.textContent = headingText;
    const paragraph = document.createElement("p");
    paragraph.textContent = paragraphText;
    section.append(heading, paragraph);
    target.append(section);
  }
  const back = document.querySelector("#legal-back");
  back.href = `/${language}/`;
  back.textContent = language === "fr" ? "Retour à MonBot" : "Back to MonBot";
})();
