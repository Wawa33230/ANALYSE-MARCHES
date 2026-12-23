# Note de reprise — Veille Appels d'Offres ADOMSENIOR

> À lire en début de prochaine session pour reprendre le fil sans tout réexpliquer.
> Dernière mise à jour : 28/07/2026.

## 1. Contexte
- **Entreprise** : ADOMSENIOR (entité **LYES SANITAIRE / ETS OUHADDAD**), 2 impasse Joliot Curie, 64110 Jurançon.
- **Interlocuteur** : **Loyk DUPORGE**, Directeur des opérations — `loyk.duporge@adomsenior.fr`.
- **Métier** : remplacement **baignoire → douche**, adaptation **PMR** / maintien à domicile,
  pose de **panneaux muraux** (pas de carrelage), pour **bailleurs sociaux**.
- **But de l'outil** : détecter automatiquement les appels d'offres pertinents et prévenir par e-mail.
  Ambition affichée : équivalent d'un outil payant type **DoubleTrade**.

## 2. Dépôt & branche
- Repo : **`Wawa33230/ANALYSE-MARCHES`** — branche de référence : **`main`**
  (contient tout l'historique des anciennes branches `claude/tender-search-tool-setup-x65gpm`
  et `claude/tool-operational-integrations-hf6lod`). Penser à mettre `main` comme branche
  par défaut sur GitHub (Settings → Branches) si ce n'est pas déjà fait.
- L'outil tourne **sur le PC de Loyk** (Windows), pas dans le cloud.

## 3. Ce qui est FAIT et OPÉRATIONNEL ✅
- **Collecte multi-sources** : BOAMP (API), TED, AWS/marches-publics.info, e-marchespublics
  (scraper), + **lecture des alertes e-mail des plateformes** (IMAP, libellé Gmail
  « Notifications AO »).
- **Scoring / filtrage** métier (mots-clés, CPV, bailleurs, exclusions) → `config.yaml`.
- **Tableau de bord HTML** avec **suivi de statut par marché** (Nouveau / À étudier /
  GO / Déposé / No-go / Écarté — persistant via localStorage, filtre « À traiter »).
- **E-MAIL UNIQUE** (28/07) : le récap ET les « actions à réaliser » partent dans **un seul
  e-mail** (`email.email_unique: true`). Avant : 2 mails, dont un se perdait.
- **Pièce jointe en ZIP** (28/07) : le tableau de bord est joint en `.zip` — un `.html`
  brut avec JavaScript était vraisemblablement filtré par Gmail (cause du « récap non reçu »).
- **Étoile ⭐ Gmail = action traitée** ; lien direct vers l'e-mail d'origine dans chaque
  action ; rappel tant que non étoilé. Détection d'étoile robustifiée (FLAGS avant/après corps).
- **Tâche planifiée fiabilisée** (28/07) : `installer-tache-hebdo.bat` propose
  **quotidien (recommandé) ou hebdo**, et active via PowerShell : **rattrapage d'un
  démarrage manqué** (StartWhenAvailable), réveil (WakeToRun), batterie, 3 réessais.
  → règle le « pas lancé lundi 8h00 ».
- **`diagnostic.bat`** (28/07) : vérifie tâche planifiée, config, mot de passe, IMAP,
  SMTP + envoie un e-mail de test. Journaux : `data/journal-envois.log` (chaque envoi),
  `data/derniere-execution.txt`, `veille-hebdo.log` (rotation > 1 Mo).
- **`mettre-a-jour.bat`** (28/07) : télécharge le ZIP de la branche, remplace les fichiers
  en conservant mot de passe / data / output, sauvegarde `config-precedente.yaml`, et
  **re-pointe la tâche planifiée** (une tâche cassée après re-téléchargement = plus possible).
- **Ouverture à toutes les plateformes** (28/07) : quand on lit un libellé dédié, TOUS les
  e-mails du libellé sont pris (le filtre Gmail fait foi) → ajouter une plateforme = ajouter
  son domaine au filtre Gmail, zéro modif de l'outil. ~20 domaines connus (labels).
- **`GUIDE-PLATEFORMES.md`** (28/07) : plan de couverture complet, plateforme par
  plateforme, avec les alertes à créer et les domaines à ajouter au filtre Gmail.
- Code retour `2` si l'e-mail n'est pas parti (visible dans le Planificateur / log).

## 4. Réglages e-mail (déjà en place)
- Google Workspace `adomsenior.fr` ; IMAP `imap.gmail.com:993`, SMTP `smtp.gmail.com:587` (STARTTLS).
- Compte lu/expéditeur/destinataire : **`loyk.duporge@adomsenior.fr`**.
- **Mot de passe d'application** Google → fichier local **`motdepasse-mail.txt`** (gitignoré),
  ou variable `VEILLE_SMTP_PASSWORD`. Ne JAMAIS le demander/stocker dans le chat.
- **Filtre Gmail** : expéditeurs plateformes → Archiver + lu + libellé `Notifications AO`.

## 5. Points EN ATTENTE / à suivre ⏳
1. **Mettre à jour le PC de Loyk** : re-télécharger UNE dernière fois le ZIP de la branche
   **`main`** (ensuite `mettre-a-jour.bat` suffira),
   puis relancer `installer-tache-hebdo.bat` (choix quotidien/hebdo + rattrapage),
   puis `diagnostic.bat` pour tout vérifier.
2. **Google Workspace en fin d'essai** (~fin juillet 2026) → doit être activé/payé sinon
   IMAP + envoi se coupent (le diagnostic le montrera en ERREUR).
3. **Créer les alertes plateformes** selon `GUIDE-PLATEFORMES.md` (AWS, e-marchespublics,
   PLACE, Maximilien, marches-securises en priorité). Règle d'or : 1 alerte = 1 mot-clé.
4. **achatpublic** : pas d'alerte nouveautés (confirmé par leur support) → couvert par
   BOAMP + relance manuelle occasionnelle.
5. Vérifier après une semaine : `data/journal-envois.log` et que le récap arrive bien
   (sinon regarder SPAM ; la pièce jointe est maintenant zippée pour éviter le filtrage).

## 6. Fichiers clés
- `config.yaml` — sources, scoring, `email:` (dont `email_unique`), `mail_alertes:`
  (dossier, `expediteurs_stricts`, expéditeurs).
- `src/main.py` — orchestration, `--email`, e-mail unique, code retour, dernière exécution.
- `src/notify.py` — SMTP, `send_recap` (actions intégrées + ZIP), `_log_send` → journal.
- `src/diagnostic.py` — vérifications config/IMAP/SMTP + mail de test (`diagnostic.bat`).
- `src/sources/mail_alertes.py` — IMAP, classification opportunité/action, étoile, labels.
- `src/dashboard.py` — tableau de bord + statuts localStorage.
- `installer-tache-hebdo.bat`, `veille-hebdo.bat`, `mettre-a-jour.bat`, `diagnostic.bat`.
- `GUIDE-PLATEFORMES.md`, `VEILLE-AUTOMATIQUE-HEBDO.md` (mode d'emploi complet).

## 7. Comment tester (sur le PC)
```
:: diagnostic complet + mail de test :
diagnostic.bat
:: vraie collecte + envoi :
schtasks /Run /TN "VeilleAO-Hebdo"
```
Puis vérifier `data/derniere-execution.txt` et `data/journal-envois.log`.

## 8. Contraintes de l'environnement Claude (pour l'assistant)
- Le proxy **bloque les sites de marchés publics** (403) → tester le scraping en direct
  est impossible ici ; tester en mode `--demo` et par tests unitaires locaux.
- Le connecteur **Gmail** de la session peut pointer vers `ets.ouhaddad@gmail.com` OU
  `loyk.duporge@adomsenior.fr` — vérifier au début.
- Ne JAMAIS demander / stocker le mot de passe d'application en clair dans le chat.

## 9. Leçons apprises (à NE PAS réapprendre)
- **Les mots-clés de recherche des sources DOIVENT dériver de la config** (scoring),
  jamais d'une liste figée dans le code. Bug réel : le connecteur AWS
  (`marches_publics_info.py`) avait une liste figée SANS « maintien à domicile » →
  le marché **SEM4V** (100% cible, publié sur AWS) n'a jamais remonté. Corrigé via
  `_queries(config)`. → Si un jour on ajoute un connecteur, il interroge la source
  avec `config.scoring.mots_cles_prioritaires (+ secondaires)`, pas une liste en dur.
- **achatpublic = non intégrable** (login + CAPTCHA hCaptcha + React). Ne pas
  retenter de scraper. Seules voies : alerte e-mail depuis le compte (à vérifier),
  surveillance manuelle, ou agrégateur payant.
- **MAPA hors BOAMP** : beaucoup de MAPA ne sont QUE sur le profil acheteur du
  bailleur (achatpublic, AWS, plateforme régionale). Couverture = alertes e-mail des
  plateformes + AWS bien interrogé + (pour du 100%) agrégateur payant.
- **Scoring par mots-clés = imprécis** : un marché parfait peut plafonner à ~75 (score
  additif borné), et « ratisser large » fait remonter du bruit (collectivités hors
  cible : Ville de Rennes, Département de la Meuse...). → **RÉSOLU** : agent IA construit (voir §10).

## 10. Agent IA de reclassement (FAIT ✅, 16/09/2026)
- **Fichier** : `src/tri_ia.py`. Relit chaque marché (objet+acheteur+type+CPV+description)
  et attribue une **note 0-100 + catégorie + raison** via le modèle Claude (SDK `anthropic`).
  **Fait autorité** : remplace `score`/`category` ; garde `score_mots_cles` pour transparence.
- **Branché** dans `main.py` après le scoring mots-clés, avant le filtrage hors_cible
  (un marché que l'IA juge hors_cible **disparaît** de la liste → règle Rennes/Meuse).
- **Optionnel & robuste** : section `ia:` dans config.yaml, `actif: false` par défaut.
  Sans clé API / hors-ligne / erreur → repli sur le score mots-clés (rien ne casse).
- **Clé API** : env `VEILLE_IA_KEY` (ou `ANTHROPIC_API_KEY`) → fichier local `cle-ia.txt`
  (gitignore, comme le mdp mail). **Ne JAMAIS demander/stocker la clé dans le chat.**
- **Coût maîtrisé** : lots de 12 + **cache** `data/ia-cache.json` (un marché déjà noté n'est
  jamais renoté) → relances quotidiennes ~0. Modèle défaut `claude-haiku-4-5` (config :
  peut passer à `claude-sonnet-5` / `claude-opus-5`).
- **Définition cible** = `DEFINITION_CIBLE` dans `tri_ia.py` (surchargeable via
  `ia.definition_cible`). Après modif → supprimer `data/ia-cache.json` pour renoter.
- **Affichage** : `dashboard.py` montre la raison IA (🤖) sous l'objet + note dans le détail.
- **Mode d'emploi utilisateur** : `GUIDE-AGENT-IA.md`.
- **À calibrer avec Loyk** : coller objet+acheteur des 3 marchés cités (2026-TX-DEPDEV-034,
  Rennes 26-86413, Meuse 26-88986) pour vérifier/ajuster la définition cible.

> Note volontairement limitée à **l'outil de veille marché**.

## 11. Couverture renforcée (nov.–déc. 2026)
- **TED** : recherche plein texte par mots-clés EN PLUS des CPV (cas raté : Grand Delta
  Habitat, classé CPV « Travaux de construction »). Mot-clé « adaptabilité » ajouté.
- **Surveillance renforcée** (`scoring.bailleurs_surveillance`) : jamais écartés par une
  règle de mots-clés + recherche AWS par nom. Actuellement : 5 OPH bretons.
- **Secteurs prioritaires de Loyk** : Bretagne, Côte d'Azur/PACA, Savoie/Haute-Savoie,
  Paris/IDF, Sud-Ouest → ~50 bailleurs ajoutés à `bailleurs_cibles` (100 au total) :
  bonus « client connu » + recherche BOAMP par nom.
- **Limite structurelle (à rappeler)** : les MAPA publiés uniquement sur un profil acheteur
  (ex. Aiguillon Construction : 0 avis BOAMP) ne sont visibles QUE via alertes e-mail
  plateforme (Mégalis Bretagne, Maximilien IDF) ou agrégateurs (francemarches,
  centraledesmarches) → libellé Gmail « Notifications AO ».
- `chercher-region.py` : recherche BOAMP ad hoc par département, triée par nb de lots.

## 12. Recherche par NOM de tous les OPH / bailleurs similaires (déc. 2026)
- **Constat (analyse 5 ans BOAMP des ~44 clients historiques)** : profil = OPH départementaux
  de départements ruraux / vieillissants, accords-cadres à bons de commande « adaptation »,
  lots géographiques ; beaucoup publient leurs MAPA **hors BOAMP** (profil acheteur).
- `scoring.bailleurs_prospects` (≈220 noms) : liste des OPH/ESH/SEM de France, établie à partir
  des **noms réels d'acheteurs BOAMP** (group_by nomacheteur) + offices connus. Pas de bonus
  « client connu » ; ils comptent comme « bailleur social » (+15) même sans indice dans le nom
  (Moselis, Podeliha, Ophea…).
- `scoring.bailleurs_surveillance` : 5 OPH bretons + clients historiques absents du BOAMP
  (Domanys, Hamaris, Manche Habitat, Noalis, Simar, Un Toit Pour Tous, Val de Berry…).
- **BOAMP Requête 3** : clients + prospects, clause précise `nomacheteur like "..."` (tous les
  mots du terme dans le nom de l'acheteur, accents/casse/tirets indifférents), paquets de 20.
  Remplace l'ancien `search()` plein texte (trop bruyant). Test 12 mois : 161 acheteurs,
  1 123 avis, quasi 100 % bailleurs (bruit résiduel : « france loire » → France Travail
  Centre-Val de Loire ; Semcoda mandataire de collectivités) → écarté par le scoring.
- **AWS (marches-publics.info)** : recherche par nom de l'acheteur = surveillance **chaque jour**
  + **roulement** de 45 prospects/jour (liste entière couverte en 5 jours ; les consultations
  restent ouvertes plusieurs semaines). Max 3 pages/acheteur, pause 0,3 s entre requêtes.
  Réglable : `scoring.aws_prospects_par_jour` (0 = désactive les prospects sur AWS).
- Toujours invisible sans alertes e-mail : achatpublic, marchés-sécurisés, Mégalis, Maximilien.
- **Vérification exhaustive (23/12/2026)** contre la liste officielle des **212 adhérents de la
  Fédération des OPH** (foph.fr/carte-des-adherents : 158 OPH, 25 sociétés de coordination,
  17 SEM + 12 hors carte). Avant : 73 non couverts (dont SEM4V, OPAC Savoie, Allier Habitat,
  Alcéane, Meldomys, Advivo…). Après : 206/212 trouvés ; les 6 restants sont écartés exprès
  (noms génériques « Le Point Commun », outre-mer, groupements dont les membres sont cherchés).
- **Petits mots ignorés** dans les noms d'acheteurs (`scoring.nom_cle` : de, la, et, &…) pour
  la clause BOAMP ET le scoring (`_found_acheteur`) : « OPAC de la Savoie » == « OPAC SAVOIE »
  (avant : OPAC SAVOIE n'était pas reconnu client connu).
- SEM4V = **client connu** (`bailleurs_cibles`, demande utilisateur 23/12/2026), pas en surveillance.
  Roulement AWS = clients connus + prospects (≈394 noms), 80/jour → cycle de 5 jours
  (avant, les clients connus n'étaient PAS cherchés par nom sur AWS).
- Pas de liste nominative dans les données publiques RPLS (anonymisées) : la source de
  référence pour les OPH est l'annuaire FOPH. Les ESH (≈170) n'ont pas d'annuaire ouvert
  équivalent : couverts via les noms réels d'acheteurs BOAMP.
- **Bretagne (23/12/2026)** : Lorient Habitat publie au BOAMP sous « OFFICE PUB HABITAT COM
  AGGL PAYS LORIE » (27 avis/5 ans dont accord-cadre plâtrerie-faïence) et Émeraude Habitation
  sous « OPH de Saint-Malo Agglomération » → variantes ajoutées aux clients connus. Ajoutés en
  prospects : SA HLM d'Armorique, Foyer d'Armor / Groupe LB Habitat, Le Logis Breton.
- **Scoring faïence** : « faïence » compte désormais comme signal métier (avant, un marché
  « plâtrerie faïence » sans le mot plomberie/sanitaire était écarté d'office). « Carrelage »
  seul ne compte que chez un bailleur (évite sols d'écoles/gymnases).
