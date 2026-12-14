# עין על טורקיה – Ein al Turkia

Surveillance automatique, à partir de sources ouvertes, des menaces de la Turquie envers Israël : déclarations des dirigeants, médias turcs, mouvements militaires et actes hostiles. Mise à jour toutes les 30 minutes, alerte immédiate sur le téléphone en cas de menace grave.

**Le site :** https://itzhakg613.github.io/ein-al-turkia/

---

## Comment ça marche

Toutes les 30 minutes, GitHub Actions :

1. **`scripts/fetch.py`** lit ~30 flux : Google News en turc, anglais, hébreu, français et arabe (requêtes ciblées sur Erdoğan, Bahçeli, Fidan, Kudüs, TSK, commerce, espace aérien…), les médias turcs (Anadolu, TRT Haber, Hürriyet, Sabah, Yeni Şafak, CNN Türk, NTV, Cumhuriyet…) et des médias israéliens filtrés sur la Turquie. Il garde seulement ce qui concerne **la Turquie et Israël** (ou l'armée turque en Syrie, Méditerranée orientale, Chypre), puis classe :
   - **Type** : déclarations · militaire · actes hostiles · divers
   - **Gravité** : 🔴 grave (menace de guerre, de « conquête de Jérusalem », d'« entrer en Israël », friction militaire directe) · 🟠 menace (rhétorique dure, boycott, espace aérien, déploiement, espions…) · ⚪ contexte
   - **Qui parle** : Erdoğan, Bahçeli, Fidan, Güler, Kalın, Kurtulmuş, Erbakan
   Les doublons (même événement dans plusieurs médias) sont regroupés.
2. **`scripts/translate.py`** traduit les titres en hébreu, français et anglais (modèles Argos gratuits, sans clé).
3. **`scripts/notify.py`** envoie une **alerte immédiate** pour chaque nouvelle menace grave.
4. **`scripts/feed.py`** écrit les flux RSS `feed.xml` (tout) et `feed-grave.xml` (graves seulement).
5. Le site (`site/`) est publié sur GitHub Pages. C'est une appli web installable sur le téléphone.

## L'indice de menace (mesurable dans le temps)

Chaque jour (heure d'Israël) reçoit un **indice de 0 à 100**, visible dans l'onglet **📈 Indice de menace** :

- chaque événement (groupe d'articles sur la même chose) rapporte des points : grave 12 · moyen 4 · suivi 1 ;
- × type : militaire 1,5 · acte hostile 1,3 · déclaration 1 · divers 0,5 ; × 1,3 si un dirigeant est nommé ;
- × écho : +15 % par source supplémentaire (max 6) ;
- indice du jour = 100 × (1 − e^(−points/80)) → 0–19 faible · 20–39 modéré · 40–59 élevé · 60–79 haut · 80+ grave.

L'onglet affiche : aujourd'hui, moyenne 7 jours (avec hausse/baisse par rapport à la semaine d'avant), moyenne 30 jours, pic du mois, le graphique sur 30 j / 90 j / 1 an / tout (par semaine au-delà de 120 jours), la décomposition par type, la part de chaque dirigeant, et une **image prête pour X**.

**La méthode est figée (v1)** : les poids sont en haut de `scripts/fetch.py` (`W_SEV`, `W_CAT`, `W_LEADER`, `K_INDEX`) et recopiés dans `site/data/history.json`. Les jours passés sont gardés pour toujours dans `history.json` ; seuls les 28 derniers jours sont recalculés à chaque scan. Si tu changes un poids, change aussi `METHOD` (v2…) : sinon les comparaisons avec le passé ne veulent plus rien dire. La mesure commence au premier scan (pas d'historique avant).

## Repris de חדר מצב

6 langues (he, en, fr, es, pt, ru) · traduction automatique avec « voir l'original » · onglets Journal / Indice / Tendances / Recherche (archive 30 jours, syntaxe `mot1 mot2`, `a, b`, `-mot`, `"phrase"`) · images pour X (alerte, résumé du jour, graphiques, indice) · texte X optimisé, lien copié pour la 1ʳᵉ réponse, bouton « répondre dans une conversation » populaire · suivi de ce que tu as déjà partagé, filtres « ⭐ à publier » et « pas encore partagé », langue des posts X · étiquette « média turc d'État / pro-gouvernemental » · appli installable · publication automatique sur X **désactivée par défaut** (`config.json` → `x.enabled`, secrets `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_TOKEN_SECRET`).

Les textes de l'interface sont générés par `scripts/build_i18n.py` (lancer `python scripts/build_i18n.py` après modification).

## Mise en route (une seule fois)

1. **Pages** : Settings → Pages → *Source* : **GitHub Actions**.
2. **Alertes sur le téléphone (ntfy, gratuit, sans compte)** :
   - Choisis un nom de canal secret et difficile à deviner, par ex. `ein-turkia-` + 10 lettres/chiffres au hasard (quiconque connaît le nom peut lire le canal).
   - Settings → Secrets and variables → Actions → **New repository secret** : nom `NTFY_TOPIC`, valeur = ton nom de canal.
   - Installe l'appli **ntfy** (Google Play / App Store) → **+** → abonne-toi au même nom de canal.
   - Test : onglet **Actions** → *סריקה והתראות* → **Run workflow** → coche *Send a test notification* → **Run**.
3. **Alertes par email (optionnel)** : ajoute les secrets `SMTP_USER` (ton adresse Gmail), `SMTP_PASS` (un *mot de passe d'application* Gmail, pas ton mot de passe normal) et `ALERT_EMAIL_TO` (l'adresse qui reçoit).

## Réglages – `config.json`

| Clé | Rôle |
|---|---|
| `feeds` | la liste des sources (on peut en ajouter ou en retirer ; `cat` donne un indice de type) |
| `alerts.min_severity` | 3 = alerte seulement pour les menaces graves ; 2 = aussi les menaces moyennes (beaucoup plus d'alertes) |
| `alerts.max_per_run` / `max_per_day` | limites anti-avalanche (5 par passage, 15 par jour) |
| `alerts.languages` | langues du texte de l'alerte (`he`, `fr`, `en`) |
| `keep_days` / `site_days` | historique gardé (30 j) / affiché sur le site (14 j) |

Les mots-clés et les règles de gravité sont en haut de `scripts/fetch.py` (listes `TURKEY`, `ISRAEL`, `LEADERS`, `KW`, `SEV3`, `SEV2`).

Pour modifier : ouvrir le fichier sur GitHub → crayon → modifier → **Commit changes**.

## Limites

Le tri est automatique (mots-clés) et peut se tromper dans les deux sens : vérifier la source avant de relayer. Certains flux de médias turcs peuvent changer d'adresse ; le scan les saute simplement (voir le journal dans l'onglet Actions). Ce n'est pas un système d'alerte : en temps réel, seul le Commandement du front intérieur fait foi.
