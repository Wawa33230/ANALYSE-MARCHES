"""Connecteur AWS - marches-publics.info (plateforme AWS-Achat).

AWS ne fournit pas de flux public officiel pour les outils tiers. On s'appuie donc
sur leur PAGE DE RECHERCHE PUBLIQUE (consultations en cours), que l'on interroge par
mots-cles et dont on analyse le HTML.

IMPORTANT : la structure exacte de cette page n'a pas pu etre verifiee depuis
l'environnement de developpement. Ce connecteur est donc DEFENSIF :
  - il essaie plusieurs formes de requete ;
  - s'il ne reconnait rien, il enregistre la page recue dans data/aws-debug.html
    (pour calibrage) et renvoie une liste vide sans bloquer le reste de l'outil.

Si tu obtiens 0 resultat AWS : envoie le fichier data/aws-debug.html, il permet
d'ajuster l'analyse en quelques minutes.
"""

from __future__ import annotations

import math
import os
import re
import time
from datetime import date
from html import unescape

from .base import http_post_form
from ..models import Tender

BASE = "https://www.marches-publics.info"
SEARCH_URL = BASE + "/Annonces/rechercher"      # formulaire de recherche
LISTER_URL = BASE + "/Annonces/lister"          # resultats (POST du formulaire)

# Requetes envoyees dans le champ "mot-cle" (txtLibre) du formulaire AWS.
# Repli si la config est indisponible (ex: appel hors contexte).
DEFAULT_QUERIES = [
    "salle de bain",
    "salle de bains",
    "accessibilite",
    "adaptation",
    "adaptation logement",
    "maintien a domicile",
    "baignoire",
    "douche",
    "PMR",
    "mobilite reduite",
    "handicap",
    "perte d'autonomie",
    "sanitaire",
]


def _queries(config) -> list[str]:
    """Les mots-cles de recherche AWS sont DERIVES de la config (mots_cles
    prioritaires + secondaires), pour rester synchronises avec le scoring : tout
    mot-cle cible (ex: 'maintien a domicile') est ainsi cherche sur AWS aussi.
    Sans cela, un marche 100% cible dont le titre n'emploie qu'un mot absent de
    la liste figee passait inapercu (cas SEM4V 'maintien a domicile')."""
    try:
        sc = config.scoring or {}
    except Exception:  # noqa: BLE001
        sc = {}
    base = list(sc.get("mots_cles_prioritaires", []) or []) + \
        list(sc.get("mots_cles_secondaires", []) or [])
    out, seen = [], set()
    for kw in base + DEFAULT_QUERIES:
        k = (kw or "").strip()
        kl = k.lower()
        if kl and kl not in seen:
            seen.add(kl)
            out.append(k)
    return out or DEFAULT_QUERIES


def _surveillance_buyers(config) -> list[str]:
    """Bailleurs sous surveillance renforcee : on interroge AWS PAR LEUR NOM pour
    capter TOUTES leurs consultations (MAPA compris), meme sans mot-cle cible."""
    try:
        sc = config.scoring or {}
    except Exception:  # noqa: BLE001
        sc = {}
    return [str(b).strip() for b in (sc.get("bailleurs_surveillance", []) or []) if str(b).strip()]


AWS_PROSPECTS_PAR_JOUR = 80   # nb de bailleurs (clients + prospects) interroges par nom chaque jour
MAX_PAGES_ACHETEUR = 3        # un bailleur a rarement plus de 3 pages d'avis en cours
PAUSE_ACHETEUR = 0.3          # secondes entre deux requetes (ne pas surcharger AWS)


def _prospects_du_jour(config) -> list[str]:
    """Tranche du jour des listes 'bailleurs_cibles' + 'bailleurs_prospects' (roulement) : toute la liste
    est interrogee en quelques jours, sans faire des centaines de requetes chaque
    matin. Les consultations restant ouvertes plusieurs semaines, rien n'est rate."""
    try:
        sc = config.scoring or {}
    except Exception:  # noqa: BLE001
        sc = {}
    # Clients connus + prospects (sans doublon) : les clients aussi publient souvent
    # leurs MAPA uniquement sur AWS (ex. SEM4V).
    prospects, vus = [], set()
    for b in list(sc.get("bailleurs_cibles", []) or []) + list(sc.get("bailleurs_prospects", []) or []):
        b = str(b).strip()
        if b and b.lower() not in vus:
            vus.add(b.lower())
            prospects.append(b)
    n = int(sc.get("aws_prospects_par_jour", AWS_PROSPECTS_PAR_JOUR) or AWS_PROSPECTS_PAR_JOUR)
    if not prospects or n <= 0 or len(prospects) <= n:
        return prospects if n > 0 else []
    tranches = math.ceil(len(prospects) / n)
    k = date.today().toordinal() % tranches
    return prospects[k * n:(k + 1) * n]


def _acheteurs_aws(config) -> list[str]:
    """Bailleurs a chercher par nom sur AWS aujourd'hui : surveillance (chaque jour)
    + tranche du jour des prospects, sans doublon."""
    out, vus = [], set()
    for n in _surveillance_buyers(config) + _prospects_du_jour(config):
        k = n.lower()
        if k not in vus:
            vus.add(k)
            out.append(n)
    return out

# Analyse par "cartes" : chaque annonce commence par "Publie le ..." sur le site AWS.
CARD_SPLIT = re.compile(r"Publi[ée]\s+le", re.IGNORECASE)
PUB_RE = re.compile(r"Publi[ée]\s+le\s*:?\s*(\d{2})/(\d{2})/(\d{2,4})", re.IGNORECASE)
DL_RE = re.compile(r"Date\s+limite\s*:?\s*(?:le\s+)?(\d{2})/(\d{2})/(\d{2,4})", re.IGNORECASE)
REF_RE = re.compile(r"r[ée]f\.?\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-/_.]{3,})", re.IGNORECASE)
HREF_RE = re.compile(r'href="([^"]+)"', re.IGNORECASE)
# Nom d'acheteur souvent suivi d'un code entre parentheses, ex "OPAC SAVOIE (73024)"
BUYER_RE = re.compile(r"([A-ZÉÈÀÂÎÔÛÇ][A-Za-zÉÈÀÂÎÔÛÇ'&\-\. ]{4,60})\s*\((\d{4,6})\)")

# Fallback : anciens liens directs vers une consultation
LINK_RE = re.compile(
    r'<a[^>]+href="([^"]*(?:onsultation|onsulter|Detail|idMarche|annonce)[^"]*)"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)


def _clean(html: str) -> str:
    text = unescape(re.sub(r"<[^>]+>", " ", html or "")).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()  # aplatit retours a la ligne / espaces multiples


def _abs(url: str) -> str:
    if url.startswith("http"):
        return url
    return BASE + ("" if url.startswith("/") else "/") + url


def _iso(d, m, y) -> str:
    y = ("20" + y) if len(y) == 2 else y
    return f"{y}-{m}-{d}"


def _parse(html: str) -> list[Tender]:
    """Analyse la page de resultats AWS par 'cartes' (une par 'Publie le ...')."""
    html = unescape(html or "")
    tenders: list[Tender] = []
    seen: set[str] = set()

    segments = CARD_SPLIT.split(html)
    for seg in segments[1:]:
        card_html = "Publie le" + seg
        # On coupe la carte au debut de la suivante (deja fait par split) ; on borne
        # aussi sur les actions de fin de carte pour ne pas deborder.
        text = _clean(card_html)

        dl = DL_RE.search(text)
        deadline = _iso(*dl.groups()) if dl else ""
        pub = PUB_RE.search(text)
        publication = _iso(*pub.groups()) if pub else ""
        refm = REF_RE.search(text)
        reference = refm.group(1).rstrip(".,;:") if refm else ""
        buyerm = BUYER_RE.search(text)
        buyer = (buyerm.group(1).strip() + f" ({buyerm.group(2)})") if buyerm else ""

        # Objet : ce qui suit la reference (ou l'acheteur), tronque avant les boutons
        objet = ""
        if refm:
            objet = text[refm.end():]
        elif buyerm:
            objet = text[buyerm.end():]
        for stop in ("Consulter l'avis", "Consulter", "Contacter", "Deposer", "DCE"):
            i = objet.find(stop)
            if i > 20:
                objet = objet[:i]
        # Retire le suffixe "[Marche alloti : N lots]" (avec ou sans accent)
        objet = re.sub(r"\[\s*March[eé]\s+alloti.*?\]", "", objet, flags=re.IGNORECASE | re.DOTALL)
        objet = re.sub(r"\s+", " ", objet).strip(" -[]").strip()
        if len(objet) < 12:
            continue

        href = HREF_RE.search(card_html)
        url = _abs(href.group(1)) if href else SEARCH_URL
        key = reference or url or objet[:40]
        if key in seen:
            continue
        seen.add(key)

        tenders.append(
            Tender(
                id=f"aws:{key}",
                source="marches-publics.info (AWS)",
                title=objet,
                reference=reference,
                buyer=buyer,
                market_type="Plateforme AWS",
                publication_date=publication,
                deadline=deadline,
                url=url,
            )
        )

    # Fallback ancien format (liens directs) si le decoupage par cartes n'a rien donne
    if not tenders:
        for href, label in LINK_RE.findall(html):
            title = _clean(label)
            if len(title) < 12:
                continue
            url = _abs(href)
            if url in seen:
                continue
            seen.add(url)
            tenders.append(Tender(id=f"aws:{url}", source="marches-publics.info (AWS)",
                                  title=title, market_type="Plateforme AWS", url=url))
    return tenders


MAX_PAGES = 10  # garde-fou : au plus 10 pages de resultats par mot-cle


def _form_payload(query: str, page: int = 1) -> dict:
    """Champs du formulaire de recherche AWS (POST /Annonces/lister).
    IDE=EC -> annonces EN COURS (pas les expirees) ; IDN=X -> toutes natures.
    On envoie plusieurs noms de parametre de page (le serveur lit celui qu'il
    reconnait, ignore les autres) pour paginer sans en connaitre le nom exact."""
    return {
        "IDE": "EC",
        "IDN": "X",
        "listeCPV": "",
        "IDP": "X",
        "IDR": "X",
        "txtLibre": query,
        "txtLibreLieuExec": "",
        "txtAcheteurNom": "",
        "txtAcheteurSiret": "",
        "txtTitulaireNom": "",
        "txtTitulaireSiret": "",
        "txtLibreAcheteur": "",
        "txtLibreVille": "",
        "txtLibreRef": "",
        "txtLibreObjet": "",
        "dateParution": "",
        "dateExpiration": "",
        "annee": "X",
        "Rechercher": "Rechercher",
        # parametres de pagination (candidats)
        "page": page,
        "NoPage": page,
        "numPage": page,
        "p": page,
    }


def _payload_by_buyer(name: str, page: int = 1) -> dict:
    """Comme _form_payload mais recherche PAR NOM D'ACHETEUR (champ txtAcheteurNom),
    sans mot-cle : remonte toutes les consultations en cours de ce bailleur."""
    p = _form_payload("", page)
    p["txtAcheteurNom"] = name
    return p


def fetch(config) -> list[Tender]:
    tenders: list[Tender] = []
    seen: set[str] = set()
    debug_html = ""

    for q in _queries(config):
        for page in range(1, MAX_PAGES + 1):
            try:
                resp = http_post_form(LISTER_URL, _form_payload(q, page),
                                      headers={"Referer": SEARCH_URL})
                html = resp.text
            except Exception as e:  # noqa: BLE001
                print(f"    /!\\ AWS ({q}, p{page}) : {e}")
                break
            if html and len(html) > len(debug_html):
                debug_html = html
            nouveaux = 0
            for t in _parse(html):
                if t.id not in seen:
                    seen.add(t.id)
                    tenders.append(t)
                    nouveaux += 1
            # Aucune nouvelle annonce sur cette page -> fin de pagination pour ce mot-cle
            # (couvre aussi le cas ou le site ignore le parametre de page).
            if nouveaux == 0:
                break

    # Recherche PAR NOM D'ACHETEUR pour les bailleurs sous surveillance renforcee :
    # remonte TOUTES leurs consultations en cours (MAPA compris), meme si le titre
    # n'emploie aucun mot-cle cible. Le scoring + l'agent IA font ensuite le tri.
    for name in _acheteurs_aws(config):
        for page in range(1, MAX_PAGES_ACHETEUR + 1):
            time.sleep(PAUSE_ACHETEUR)
            try:
                resp = http_post_form(LISTER_URL, _payload_by_buyer(name, page),
                                      headers={"Referer": SEARCH_URL})
                html = resp.text
            except Exception as e:  # noqa: BLE001
                print(f"    /!\\ AWS (acheteur '{name}', p{page}) : {e}")
                break
            nouveaux = 0
            for t in _parse(html):
                if t.id not in seen:
                    seen.add(t.id)
                    tenders.append(t)
                    nouveaux += 1
            if nouveaux == 0:
                break

    if not tenders:
        # On enregistre la page de resultats pour calibrage
        try:
            os.makedirs("data", exist_ok=True)
            with open(os.path.join("data", "aws-debug.html"), "w", encoding="utf-8") as f:
                f.write(debug_html or "(aucune reponse recue de marches-publics.info)")
            print("    (i) AWS : aucune annonce reconnue. Page de resultats enregistree")
            print("        dans data\\aws-debug.html -> envoie ce fichier pour calibrage.")
        except Exception:
            pass

    return tenders
