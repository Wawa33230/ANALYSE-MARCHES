"""Moteur de scoring : attribue a chaque marche un score de pertinence 0-100
et une categorie (prioritaire / a regarder / hors cible).

Principe :
  - on additionne des bonus (mots-cles cible, CPV, type de marche, bailleur social)
  - on detecte les exclusions "grosse plomberie" MAIS sans jeter un marche qui
    contient un vrai signal "salle de bain / accessibilite" (cas des marches
    multi-lots du type "electricite, plomberie, menuiseries" = France Loire).
  - on signale (sans exclure) les marches orientes carrelage/faience.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Iterable

from .models import Tender


def as_text(value) -> str:
    """Convertit n'importe quelle valeur (texte, liste, None...) en chaine de caracteres."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(as_text(v) for v in value)
    return str(value)


def normalize(text) -> str:
    """Minuscule + suppression des accents, pour comparer sans se soucier de la casse.

    Les SEPARATEURS (traits d'union, apostrophes, ponctuation) sont transformes en
    espaces : ainsi "Haute-Savoie Habitat" == "haute savoie habitat", "Cote d'Azur"
    == "cote d azur", "l'habitat" == "l habitat". Sans cela, un acheteur ecrit avec
    un trait d'union (Haute-Savoie) n'etait pas reconnu comme client connu.
    """
    text = as_text(text)
    if not text:
        return ""
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return text.strip()


def _found(keywords: Iterable[str], haystack: str) -> list[str]:
    """Retourne la liste des mots-cles presents dans le texte.

    On exige un DEBUT de mot (\\b) pour eviter qu'un mot-cle court matche au milieu
    d'un autre mot (ex: 'ite' dans 'accessibilite'), tout en autorisant les suffixes
    (pluriels) : 'douche' matche 'douches', 'salle de bain' matche 'salle de bains'.
    """
    hits = []
    for kw in keywords or []:
        nk = normalize(kw)
        if nk and re.search(r"\b" + re.escape(nk), haystack):
            hits.append(kw)
    return hits


# Petits mots ignores dans les NOMS d'acheteurs : "OPAC de la Savoie" == "OPAC Savoie",
# "OPAC Saone & Loire" == "opac saone et loire".
MOTS_VIDES_NOMS = {"de", "la", "le", "les", "du", "des", "l", "d", "et", "en", "sa", "a", "au", "aux"}


def nom_cle(text: str) -> str:
    """Nom d'acheteur normalise sans les petits mots (de, la, et, &...)."""
    return " ".join(w for w in normalize(text).split() if w not in MOTS_VIDES_NOMS)


def _found_acheteur(noms: Iterable[str], buyer: str) -> list[str]:
    """Comme _found, mais pour des noms de bailleurs : insensible aux petits mots."""
    b = " " + nom_cle(buyer) + " "
    hits = []
    for n in noms or []:
        k = nom_cle(n)
        if k and re.search(r"\b" + re.escape(k), b):
            hits.append(n)
    return hits


def _parse_date(value) -> date | None:
    if not value:
        return None
    s = str(value)
    # On garde juste la partie date (avant un eventuel "T" ou espace)
    s = s.replace("T", " ").split(" ")[0].strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def compute_days_left(tender: Tender) -> int | None:
    d = _parse_date(tender.deadline)
    if not d:
        return None
    return (d - date.today()).days


def score_tender(tender: Tender, scoring_cfg: dict) -> Tender:
    """Calcule score, categorie, mots-cles trouves et drapeaux pour un marche."""

    text = normalize(" ".join([as_text(tender.title), as_text(tender.description), as_text(tender.buyer)]))
    buyer_n = normalize(tender.buyer)
    type_n = normalize(tender.market_type)

    score = 0
    matched: list[str] = []
    flags: list[str] = []

    # 1) Mots-cles prioritaires (coeur du metier) : +18 chacun, plafond 60
    prio_hits = _found(scoring_cfg.get("mots_cles_prioritaires", []), text)
    score += min(len(prio_hits) * 18, 60)
    matched += prio_hits

    # 2) Mots-cles secondaires (contexte plomberie/sanitaire) : +6, plafond 24
    sec_hits = _found(scoring_cfg.get("mots_cles_secondaires", []), text)
    score += min(len(sec_hits) * 6, 24)
    matched += sec_hits

    # 3) Mots-cles "panneaux muraux" (ta specificite) : +12, plafond 24
    pan_hits = _found(scoring_cfg.get("mots_cles_panneaux", []), text)
    score += min(len(pan_hits) * 12, 24)
    matched += pan_hits

    # 4) CPV cibles : bonus selon le bareme du config
    cpv_cfg = scoring_cfg.get("cpv_cibles", {}) or {}
    cpv_codes = [str(c)[:8] for c in (tender.cpv or [])]
    cpv_hit = False
    for code, pts in cpv_cfg.items():
        code8 = str(code)[:8]
        if any(cc.startswith(code8) or code8.startswith(cc[:8]) for cc in cpv_codes):
            score += int(pts)
            cpv_hit = True
            matched.append(f"CPV {code}")

    # 5) Acheteur = CLIENT DEJA CONNU (ex-apporteur) ? gros bonus +28
    client_connu = _found_acheteur(scoring_cfg.get("bailleurs_cibles", []), tender.buyer or "")
    # Bailleur social : indice dans le nom (habitat, oph, hlm...) OU bailleur de la
    # liste des prospects (certains ont un nom de marque sans indice : Moselis, Podeliha...).
    bailleur_social = (_found(scoring_cfg.get("indices_bailleur", []), buyer_n)
                       or _found_acheteur(scoring_cfg.get("bailleurs_prospects", []), tender.buyer or ""))
    if client_connu:
        score += 28
        flags.append("★ client connu")
    elif bailleur_social:
        score += 15
        flags.append("bailleur social")
    # Acheteur identifie comme bailleur (sert a ne pas l'exclure comme "collectivite")
    is_bailleur = bool(client_connu or bailleur_social)

    # 6) Type de marche favorable (accord-cadre / bons de commande) : +12
    if _found(scoring_cfg.get("types_favorables", []), type_n + " " + text):
        score += 12
        flags.append("accord-cadre")

    # --- Signaux de cible ---
    # Signal FORT "salle de bain" : un vrai mot-cle baignoire/douche/accessibilite/PMR...
    has_bathroom = bool(prio_hits)
    # Signal "coeur" : salle de bain OU CPV plomberie/sanitaire (protege les marches
    # type France Loire : "entretien courant ... plomberie", CPV 45330000)
    has_core = has_bathroom or cpv_hit
    # Signal minimal "plomberie sanitaire" pour etre retenu du tout
    has_plumb = has_core or bool(sec_hits) or any(
        w in text for w in ("plomberie", "sanitaire", "salle de bain", "salle d eau")
    )
    # FAIENCE = revetement mural de salle de bain -> signal metier (on y repond en
    # variante panneaux). Ex. Lorient Habitat "accord-cadre platrerie faience".
    # CARRELAGE seul : seulement chez un bailleur (sinon sols d'ecoles, gymnases...).
    if not has_plumb and (re.search(r"\bfaience", text)
                          or (re.search(r"\bcarrel", text) and (bailleur_social or client_connu))):
        has_plumb = True

    excluded = False

    # 6b) Filtrage par TYPE D'ACHETEUR (optionnel).
    #     Par defaut on NE restreint PAS : on ratisse large (tous acheteurs, toutes
    #     procedures dont MAPA) et le SCORING fait l'entonnoir. Les deux exclusions
    #     ci-dessous ne s'appliquent QUE si on les active explicitement en config.
    if not is_bailleur:
        if scoring_cfg.get("exclure_collectivites", False) and _found(
            scoring_cfg.get("mots_cles_collectivites", []), buyer_n
        ):
            excluded = True
            flags.append("non-bailleur (collectivite)")
        elif scoring_cfg.get("uniquement_bailleurs", False):
            if buyer_n.strip():
                excluded = True
                flags.append("non-bailleur")
            else:
                flags.append("acheteur a verifier")
        elif _found(scoring_cfg.get("mots_cles_collectivites", []), buyer_n):
            # Gardé, mais signalé : ce n'est pas un bailleur social identifié.
            flags.append("acheteur : collectivite")

    # 7a) Exclusion CONSTRUCTION / GROS OEUVRE (tu fais UNIQUEMENT de la renovation SDB).
    #     On ecarte SAUF si un vrai mot-cle salle de bain est present.
    constr_hits = _found(scoring_cfg.get("mots_cles_construction", []), text)
    if constr_hits:
        if has_bathroom:
            score -= min(len(constr_hits) * 4, 12)
            flags.append("autres travaux: " + ", ".join(constr_hits[:3]))
        else:
            excluded = True
            flags.append("construction/gros oeuvre (hors cible)")

    # 7a-bis) Exclusion MAINTENANCE / ENTRETIEN COURANT (contrats de maintenance generale).
    #     On ecarte SAUF si un vrai mot-cle salle de bain / accessibilite est present
    #     OU si l'acheteur est un CLIENT CONNU : un accord-cadre d'entretien courant
    #     "plomberie / menuiseries / logements" d'un bailleur deja client peut inclure
    #     un lot ou des bons de commande de renovation de salle de bain (cas France
    #     Loire : "entretien courant des logements en electricite, plomberie et
    #     menuiseries" = marche CIBLE). On le GARDE (signale) au lieu de l'ecarter.
    maint_hits = _found(scoring_cfg.get("mots_cles_maintenance", []), text)
    if maint_hits and not has_bathroom:
        if client_connu:
            flags.append("entretien courant (client connu : lot SDB possible)")
        else:
            excluded = True
            flags.append("entretien courant (hors adaptation)")

    # 7b) Exclusion "grosse plomberie" / chauffage / eau chaude sanitaire collective.
    #     IMPORTANT : on ecarte sauf VRAI mot-cle salle de bain (has_bathroom), et NON
    #     sur le simple CPV plomberie (45330000) qui est partage avec l'eau chaude/chauffage.
    #     C'est ce qui elimine les marches "production d'eau chaude sanitaire / exploitation".
    excl_hits = _found(scoring_cfg.get("mots_cles_exclus", []), text)
    if excl_hits:
        if has_bathroom:
            score -= min(len(excl_hits) * 3, 9)
            flags.append("autres lots: " + ", ".join(excl_hits[:3]))
        else:
            excluded = True
            flags.append("hors metier: " + ", ".join(excl_hits[:3]))

    # 7c) Pertinence minimale : sans aucun signal plomberie/sanitaire -> hors cible
    if not has_plumb:
        excluded = True

    # 7d) Nature du marche : la renovation de SDB est un TRAVAUX. Les contrats
    #     d'exploitation/maintenance chauffage sont des SERVICES -> on retrograde.
    nature = type_n
    if "travaux" in nature:
        score += 6
    elif "service" in nature:
        score -= 12
        if not has_bathroom:
            flags.append("marche de services")
    elif "fourniture" in nature:
        score -= 6

    # 8) Signal CARRELAGE / FAIENCE.
    #  IMPORTANT (regle metier) : les marches de salle de bain sont TRES rarement
    #  publies en "panneaux muraux". Ils sont le plus souvent publies en FAIENCE,
    #  avec VARIANTES AUTORISEES -> ce qui permet a ADOMSENIOR de repondre en
    #  panneaux muraux. Un marche faience est donc une CIBLE, PAS un marche a
    #  ecarter ni a retrograder. On le SIGNALE seulement (rappel : proposer la
    #  variante panneau), sans penalite.
    carr_hits = _found(scoring_cfg.get("mots_cles_carrelage", []), text)
    if carr_hits:
        flags.append("faience -> repondre en variante panneau")

    # 8b) VARIANTES autorisees = notre porte d'entree sur les marches faience.
    #     Signal informatif (le jugement fin est laisse a l'agent IA).
    if re.search(r"\bvariante", text):
        flags.append("variantes possibles")

    # 9) Mention amiante (frequent sur ce type de marche -> rappel SS4)
    if "amiante" in text:
        flags.append("amiante (SS4)")

    # 9b) SURVEILLANCE RENFORCEE (OPH prioritaires, ex: bailleurs bretons cibles).
    #     Pour ces acheteurs, on ne laisse JAMAIS une regle de mots-cles ecarter un
    #     marche : il remonte au moins en "a regarder", et c'est l'agent IA qui
    #     tranche ensuite (il reclasse en hors_cible si c'est vraiment hors sujet).
    #     Objectif : ne RATER AUCUN marche de ces bailleurs par un filtre trop brutal.
    seuil_a = scoring_cfg.get("seuil_a_regarder", 28)
    if _found_acheteur(scoring_cfg.get("bailleurs_surveillance", []), tender.buyer or ""):
        flags.append("🔎 surveillance renforcee")
        excluded = False
        if score < seuil_a:
            score = seuil_a

    # Bornage 0-100
    score = max(0, min(100, score))

    # Categorisation
    seuil_p = scoring_cfg.get("seuil_prioritaire", 55)
    if excluded:
        category = "hors_cible"
    elif score >= seuil_p:
        category = "prioritaire"
    elif score >= seuil_a:
        category = "a_regarder"
    else:
        category = "hors_cible"

    tender.days_left = compute_days_left(tender)
    if tender.days_left is None:
        # Date limite inconnue (frequent sur TED) : on previent au lieu de laisser croire
        # que le marche est ouvert. A verifier via le lien officiel.
        flags.append("⚠ date a verifier")

    tender.score = score
    tender.category = category
    tender.matched = sorted(set(matched), key=lambda x: x.lower())
    tender.flags = flags
    return tender
