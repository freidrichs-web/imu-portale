"""Lettura delle aliquote IMU dalle delibere in testo libero (anni prima del prospetto ministeriale del 2025,
IMIS/GIS del Trentino-Alto Adige).

Le delibere di quegli anni mescolano IMU, TASI e TARI (IUC), riportano limiti di legge, aliquote dello
Stato, riduzioni della base imponibile e aliquote degli anni precedenti. Il lettore:

1. riconosce le aliquote: numero seguito da %, ‰, "per mille", "per cento" (anche "1,80 (uno/otto) per
   mille"), oppure numero a fine riga in una tabella la cui intestazione indica l'unità ("Aliquote IMU ‰");
2. scarta quelle della TASI/TARI (l'ultimo tributo nominato prima del numero non è l'IMU), i limiti di
   legge, le quote dello Stato, le riduzioni ("ridotta del 25%", "base imponibile al 50%"), i valori fuori
   scala (oltre 1,2% / 12‰);
3. assegna la fattispecie dal testo che descrive il numero: quello che lo precede dall'ultimo numero o
   punto elenco, oppure, se lì non c'è descrizione, quello che lo segue ("0,86% per tutte le categorie...");
   le parti dopo "esclusi", "ad eccezione" non contano;
4. se il dispositivo (dopo l'ultimo "DELIBERA") contiene aliquote IMU usa solo quelle, altrimenti il testo
   intero (delibere che approvano "la proposta sopra riportata" o confermano le aliquote elencate in premessa).
"""

import re
from typing import Any, Dict, List

ALIQUOTA = re.compile(
    r"(?<![\d.,/])(\d{1,2}(?:[.,]\d{1,4})?)\)?\s*(?:\([^)\d]{1,30}\)\s*)?(%|‰|per\s*mille|per\s*cento|x\s*mille)",
    flags=re.IGNORECASE,
)
# riga di tabella senza unità: "... Aree fabbricabili 9,60" (l'unità è nell'intestazione)
NUMERO_FINE_RIGA = re.compile(r"(?<![\d.,/€])(\d{1,2},\d{1,2})\s*$", flags=re.MULTILINE)
INTESTAZIONE_UNITA = re.compile(r"aliquot\w*[^\n]{0,60}?(‰|per\s*mille|%)", flags=re.IGNORECASE)
# tabelle delle aliquote senza unità accanto ai numeri: "Aree fabbricabili 10", "Abitazione ... 4,00 (quattro) per",
# "Unità ... 6 € 200,00", "10,60 (interamente al Comune)", "| 9 |Aree fabbricabili | 10,60 _ |"
INTESTAZIONE_TABELLA = re.compile(r"aliquot\w*", flags=re.IGNORECASE)
INTESTAZIONE_UNITA_LARGA = re.compile(r"aliquot\w*[^‰%]{0,80}?(‰|per\s*mille|%|per\s*cento)", flags=re.IGNORECASE | re.DOTALL)
NUMERO_TABELLA = re.compile(
    r"(?<![\d.,/€])(\d{1,2}(?:[.,]\d{1,4})?)"
    r"(?:\s*\([^)\n]{1,40}\))?"            # (quattrovirgolazero) / (interamente al Comune)
    r"(?:\s*per)?"                           # "per" con "mille" a capo dopo altro testo
    r"(?:\s*€\s*\d{1,3}(?:\.\d{3})*,\d{2})?"   # detrazione nella colonna dopo
    r"[\s|_—–\-.”\"']*$",
    flags=re.MULTILINE,
)
_RIGA_CON_LETTERE = re.compile(r"[A-Za-zÀ-ÿ]{3,}")
_NON_ALIQUOTA = re.compile(r"present|assent|astenut|favorevol|contrar|votant|\bpag\.?\b|pagina|\btot\.|totale|\bore\b|"
                           r"consiglier|sindaco|assessor|seduta|convocazion|\bdi\s+\d+\s*$", flags=re.IGNORECASE)

# ILIA: imposta locale immobiliare autonoma del Friuli Venezia Giulia (L.R. 17/2022), al posto dell'IMU dal 2023
TRIBUTO_IMU = re.compile(r"\bI\.?M\.?U\b|imposta\s+municipale|\bIMIS\b|\bIMI\b|\bGIS\b|\bILIA\b|"
                         r"imposta\s+locale\s+immobiliare", flags=re.IGNORECASE)
TRIBUTO_ALTRO = re.compile(r"\bTASI\b|servizi\s+indivisibili|\bTARI\b|\bTARES\b|tassa\s+(?:sui\s+)?rifiuti", flags=re.IGNORECASE)

LIMITE = re.compile(
    r"sino\s+a|fino\s+a|non\s+pu[oò]\s+(?:eccedere|superare)|non\s+superiore|massim[ao]|minim[ao]|range|"
    r"incrementabil|riducibil|aumentarl|eccedente\s+l.aliquota|parte\s+eccedente|raggiunger|diminuirl|ridurl|azzerarl|variazion|in\s+aumento|in\s+diminuzione|"
    r"aumentata|diminuita|elevata|ridotta\s+(?:sino|fino)|maggiorazione|limite|standard|"
    r"fissata\s+al|stabilit[ao]\s+(?:dalla|dal)\s+(?:legge|comma|art)|previst[ao]\s+(?:dalla|dal)\s+(?:legge|comma|art)",
    flags=re.IGNORECASE,
)
STATO_DOPO = re.compile(r"^[^\d]{0,30}(riservat|spettanza\s+statal|allo\s+stato|quota\s+statal|dello\s+stato)", flags=re.IGNORECASE)
RIDUZIONE = re.compile(
    r"(riduz\w*|ridott\w*|ridurre|abbattiment\w*|base\s+imponibile|abbattut\w*|imposta\s+dovuta|detrazion\w*|"
    r"percentual\w*|pari\s+al|nella\s+misura\s+del)\W*(?:\w+\W+){0,3}$",
    flags=re.IGNORECASE,
)
# "aliquota pari al 6 per mille", "aliquota nella misura del 8,60‰": "pari al" e "nella misura del" riferiti
# all'aliquota non sono una riduzione
ALIQUOTA_PARI = re.compile(r"aliquot\w*\W+(?:\w+\W+){0,3}(?:pari\s+a|nella\s+misura|in\s+misura|nella\s+percentuale)\w*\W+(?:\w+\W+){0,1}$",
                           flags=re.IGNORECASE)
# testo di legge citato: "è pari allo 0,5 per cento e il Comune ... può aumentarla di 0,1 punti"
LEGGE_DOPO = re.compile(r"^[^;]{0,140}?\b(?:pu[oò]|possono)\s+(?:solo\s+)?(?:aumentarl|ridurl|diminuirl|azzerarl|modificarl)|"
                        r"^[^;]{0,60}?con\s+possibilit|^\s*\(\s*art\.?\s*\d",
                        flags=re.IGNORECASE)
# intervalli di legge: "nella misura compresa tra zero e 1,06%", "tra 0,76% e 1,06%", "da 0,46 a 1,06%"
INTERVALLO = re.compile(r"compres[ao]\s+tra\s*(?:zero|[\d,.]+\s*(?:%|‰|per\s*(?:mille|cento))?)?\s*(?:e\s*)?$|"
                        r"\btra\s+(?:zero|[\d,.]+\s*(?:%|‰|per\s*(?:mille|cento))?)\s+e\s*$|"
                        r"\bda\s+[\d,.]+\s*(?:%|‰|per\s*(?:mille|cento))?\s+a\s*$", flags=re.IGNORECASE)
# "l'aliquota di base è pari allo 0,86 per cento", "gettito ... ad aliquota pari allo 0,76%": valori di legge
ALIQUOTA_DI_LEGGE = re.compile(r"di\s+base|aliquota\s+base|(?<!ali)quota\s+pari|gettito|riservat|allo\s+stato", flags=re.IGNORECASE)
RIDUZIONE_DOPO = re.compile(r"^\s*(?:\)|\.)?\s*(della\s+base|di\s+riduzione|dell.imposta|del\s+valore|di\s+sconto)", flags=re.IGNORECASE)

ESCLUSIONI = re.compile(r"\b(esclus[oaie]|esclusion\w*|ad\s+eccezione|eccett\w*|tranne|diversi\s+da|diverse\s+da|ad\s+esclusione|fatta\s+eccezione|"
                        r"non\s+(?:siano|sono|legat\w*|costituent\w*|adibit\w*|rientrant\w*))\b",
                        flags=re.IGNORECASE)

# in ordine: prima le fattispecie specifiche, l'aliquota ordinaria per ultima
CATEGORIE = [
    ("assimilazione_anziani_disabili", r"anzian\w*.{0,80}(?:ricover|istitut)|(?:ricover|istitut).{0,80}anzian|disabil\w*.{0,60}ricover"),
    ("comodato_gratuito", r"comodat\w*"),
    ("canone_concordato", r"canone\s+concordat\w*|locat\w*\s+a\s+canone|l\.?\s*431|legge\s+n?\.?\s*431"),
    ("fabbricati_costruiti_merce", r"costruit\w*\s+(?:e\s+destinat\w*\s+)?(?:dall.impresa\s+costruttrice\s+)?(?:alla\s+)?vendita|beni\s+merce|immobili\s+merce"),
    ("fabbricati_rurali_strumentali", r"rural\w*\s+(?:ad\s+uso\s+)?strumental\w*|strumental\w*\s+all.attivit\w*\s+agricol\w*|\bD\s*/\s*10\b"),
    ("abitazione_principale_lusso", r"abitazion\w*\s+principal\w*|\bA\s*/?\s*1\s*,?\s*A\s*/?\s*8\b"),
    ("terreni_agricoli", r"terren\w*"),
    ("aree_fabbricabili", r"aree\s+(?:fabbricabil\w*|edificabil\w*)|area\s+fabbricabile"),
    ("gruppo_d_stato", r"(?:gruppo|categori\w*|cat\.)\s*(?:catastal\w*\s*)?[\"“”']?D\b(?!\s*/\s*10)|\bD\s*/\s*[1-9]\b|fabbricat\w*\s+produttiv\w*|immobili\s+produttiv\w*|ad\s+uso\s+produttivo"),
    ("altri_fabbricati", r"ordinari\w*|di\s+base|aliquota\s+base|\baltr[ie]\b|restant\w*|tutt[ie]\s+(?:gli|le|i)\b|"
                         r"general\w*|residual\w*|non\s+rientrant\w*|non\s+inclus\w*|fabbricat\w*|unit\w*\s+immobiliar\w*|immobil\w*"),
]
CATEGORIE = [(c, re.compile(p, flags=re.IGNORECASE | re.DOTALL)) for c, p in CATEGORIE]
PUNTO_ELENCO = re.compile(r"(?:^|\n)\s*(?:[•\-–o©*▪]|\d{1,2}[.)]|[a-zA-Z][.)])\s", flags=re.MULTILINE)
LETTERE = re.compile(r"[A-Za-zÀ-ÿ]{3,}")


def _valore(numero: str) -> float | None:
    try:
        return round(float(numero.replace(".", ",").replace(",", ".")), 4)
    except ValueError:
        return None


# aliquota ordinaria scritta per esclusione: "Altri fabbricati (fabbricati diversi dall'abitazione principale e
# dai fabbricati del gruppo D)", "Immobili diversi dall'abitazione principale...", "Regime ordinario...":
# nomina altre fattispecie solo per escluderle, quindi viene prima di tutte
ORDINARIA_PER_ESCLUSIONE = re.compile(
    r"^\W*(?:(?:\d{1,2}|[a-z])\s*[.)|-]?\s+)?(?:aliquota\s+(?:per\s+)?(?:(?:i|gli|le|tutti|tutte)\s+)*)?"
    r"(?:altr[ie]\s+(?:fabbricat|immobil|unit)|restant\w*\s+(?:fabbricat|immobil|unit)|"
    r"(?:fabbricat\w*|immobil\w*|unit\w*\s+immobiliar\w*)\s+divers\w*\s+da|"
    r"regime\s+ordinario|aliquota\s+ordinaria|aliquota\s+(?:di\s+)?base\b(?!\s+per\s+(?:l|gli|i)\W)|tutt[ie]\s+(?:gli|le)\s+altr)",
    flags=re.IGNORECASE)


def categoria(descrizione: str) -> str:
    # la voce comincia dopo l'ultimo ";" (prima ci sono le voci precedenti dell'elenco)
    voce = re.split(r";\s", descrizione)[-1]
    if ORDINARIA_PER_ESCLUSIONE.search(voce.strip()):
        return "altri_fabbricati"
    if voce != descrizione and len(LETTERE.findall(voce)) >= 2:
        trovata = _categoria_semplice(voce)
        if trovata:
            return trovata
    return _categoria_semplice(descrizione)


def _categoria_semplice(descrizione: str) -> str:
    testo = ESCLUSIONI.split(descrizione, maxsplit=1)[0]
    for cod, pattern in CATEGORIE:
        if pattern.search(testo):
            return cod
    return ""


def _tributo_precedente(testo: str, pos: int) -> str:
    """'imu' o 'altro' secondo l'ultimo tributo nominato prima della posizione (finestra di 2500 caratteri)."""
    finestra = testo[max(0, pos - 2500):pos]
    ultimo_imu = max((m.end() for m in TRIBUTO_IMU.finditer(finestra)), default=-1)
    ultimo_altro = max((m.end() for m in TRIBUTO_ALTRO.finditer(finestra)), default=-1)
    return "altro" if ultimo_altro > ultimo_imu else "imu"


def _numeri_tabella(testo: str, gia_trovati) -> List[tuple]:
    """Numeri a fine riga nelle tabelle delle aliquote che non scrivono l'unità accanto al numero.

    Vale solo sotto un'intestazione che nomina le aliquote (entro 3000 caratteri). Il numero deve chiudere
    una riga con una descrizione, oppure stare da solo su una riga dopo una descrizione e prima di un'altra
    riga con solo un numero (il numero d'ordine della riga successiva). L'unità è quella dell'intestazione;
    se non c'è, per mille quando nella tabella c'è un valore oltre 1,2, altrimenti per cento."""
    occupati = [(s, e) for s, e, _, _ in gia_trovati]
    righe = testo.split("\n")
    inizi = []
    pos = 0
    for r in righe:
        inizi.append(pos)
        pos += len(r) + 1
    gruppi: Dict[int, List[tuple]] = {}
    for i, riga in enumerate(righe):
        m = NUMERO_TABELLA.search(riga)
        if not m:
            continue
        inizio = inizi[i] + m.start(1)
        if any(s <= inizio < e for s, e in occupati):
            continue
        # più di due numeri con la virgola sulla riga: tabella a più colonne (base, aumento, totale, TASI)
        if len(re.findall(r"(?<![\d.,])\d{1,4}[.,]\d{1,4}(?![\d.,])", riga)) > 2:
            continue
        prima_nella_riga = riga[:m.start(1)]
        intero = not re.search(r"[.,]", m.group(1))
        contesto = " ".join(righe[max(0, i - 2):i]) + " " + prima_nella_riga
        if _NON_ALIQUOTA.search(riga) or _NON_ALIQUOTA.search(righe[i - 1] if i else ""):
            continue
        # la riga (con le due prima) deve descrivere una fattispecie IMU; un numero intero solo se la
        # descrizione è sulla stessa riga (i numeri interi sono spesso presenze, pagine, numeri d'ordine)
        if not categoria(contesto[-300:]) or (intero and not categoria(prima_nella_riga) and _RIGA_CON_LETTERE.search(prima_nella_riga)):
            continue
        if _RIGA_CON_LETTERE.search(prima_nella_riga):
            # "comma 3" "n. 160" "art. 9" "lett. b) 2": riferimenti normativi, non aliquote
            if re.search(r"(?:comm[ai]|\bn\.?|art\.?|lett\.?|\bcat\.?|categori\w*|legge|d\.?\s*lgs\.?|anno|del|punto|pag\.?|[A-Z]\s*/)\s*$",
                         prima_nella_riga, flags=re.IGNORECASE):
                continue
        else:
            if prima_nella_riga.strip(" |_"):
                continue
            # numero da solo sulla riga: aliquota se segue una descrizione e precede il numero della riga dopo
            prec = next((r for r in reversed(righe[max(0, i - 3):i]) if r.strip()), "")
            succ = next((r for r in righe[i + 1:i + 4] if r.strip()), "")
            if not _RIGA_CON_LETTERE.search(prec) or prec.rstrip().endswith(":") or not re.fullmatch(r"\s*\d{1,2}\s*[.)]?\s*", succ):
                continue
        intest = list(INTESTAZIONE_TABELLA.finditer(testo, max(0, inizio - 3000), inizio))
        if not intest:
            continue
        gruppi.setdefault(intest[0].start(), []).append((inizio, inizi[i] + m.end(1), m.group(1)))
    tutti = [n for numeri in gruppi.values() if len(numeri) >= 2 for n in numeri]
    if not tutti:
        return []
    tutti.sort()
    # unità: quella scritta nell'intestazione più vicina prima della tabella; se non c'è, per mille quando
    # un valore supera 1,2 (le aliquote per cento arrivano al più a 1,14), altrimenti per cento
    u = None
    for m in INTESTAZIONE_UNITA_LARGA.finditer(testo, max(0, tutti[0][0] - 3000), tutti[0][0]):
        u = m
    if u:
        unita = "percentuale" if u.group(1) == "%" or "cento" in u.group(1).lower() else "per_mille"
    else:
        valori = [v for _, _, n in tutti if (v := _valore(n)) is not None and v <= 12]
        unita = "per_mille" if valori and max(valori) > 1.2 else "percentuale"
    return [(s, e, n, unita) for s, e, n in tutti]


def _candidati_tabella(testo: str) -> List[Dict[str, Any]]:
    """Aliquote delle tabelle senza unità accanto ai numeri (lettore v4). La fattispecie è quella della
    riga: il testo prima del numero sulla stessa riga e, se non basta, le righe sopra fino alla riga
    precedente della tabella (quella che chiude con un'aliquota) o al numero d'ordine della riga."""
    gia = [(m.start(), m.end(), m.group(1), "") for m in ALIQUOTA.finditer(testo)]
    numeri = _numeri_tabella(testo, gia)
    if not numeri:
        return []
    righe = testo.split("\n")
    inizi, pos = [], 0
    for r in righe:
        inizi.append(pos)
        pos += len(r) + 1
    import bisect

    def riga_di(p: int) -> int:
        return bisect.bisect_right(inizi, p) - 1

    righe_con_aliquota = {riga_di(s) for s, _, _, _ in numeri} | {riga_di(s) for s, _, _, _ in gia}
    risultati = []
    for inizio, fine, numero, unita in numeri:
        val = _valore(numero)
        if val is None or val > (1.2 if unita == "percentuale" else 12.0):
            continue
        i = riga_di(inizio)
        pezzi = [testo[inizi[i]:inizio]]
        # la riga intera della tabella: si sale finché non si trova la riga precedente (che chiude con
        # un'aliquota), il numero d'ordine da solo, o la prima riga di questa voce ("3 Aree fabbricabili")
        if not re.match(r"\s*\|?\s*\d{1,2}\s*[.)|]?\s+[A-Za-zÀ-ÿ]", pezzi[0]):
            j = i - 1
            while j >= 0 and i - j <= 6 and j not in righe_con_aliquota:
                r = righe[j]
                if re.fullmatch(r"\s*\d{1,2}\s*[.)|]?\s*", r) or re.search(r"esent[ei]\s*$", r, flags=re.IGNORECASE):
                    break
                pezzi.insert(0, r)
                if re.match(r"\s*\|?\s*\d{1,2}\s*[.)|]?\s+[A-Za-zÀ-ÿ]", r):
                    break
                j -= 1
        cat = categoria(" ".join(pezzi)[-400:])
        if not cat:
            continue
        descr = re.sub(r"\s+", " ", " ".join(pezzi)).strip()
        if LIMITE.search(descr[-90:]) or INTERVALLO.search(descr[-60:]) or STATO_DOPO.search(testo[fine:fine + 60]):
            continue
        if _tributo_precedente(testo, inizio) != "imu":
            continue
        risultati.append({
            "pos": inizio,
            "categoria_codice": cat,
            "descrizione_riga": descr[-200:],
            "aliquota_valore": val,
            "aliquota_raw": numero,
            "unita_misura": unita,
            "modalita_estrazione": "testo_tabella",
        })
    return risultati


def _candidati(testo: str) -> List[Dict[str, Any]]:
    trovati = []
    for m in ALIQUOTA.finditer(testo):
        unita = "percentuale" if m.group(2).strip() in ("%",) or "cento" in m.group(2).lower() else "per_mille"
        trovati.append((m.start(), m.end(), m.group(1), unita))
    # numeri a fine riga sotto un'intestazione con l'unità
    for m in NUMERO_FINE_RIGA.finditer(testo):
        if any(s <= m.start() < e for s, e, _, _ in trovati):
            continue
        intest = list(INTESTAZIONE_UNITA.finditer(testo, max(0, m.start() - 3000), m.start()))
        if not intest:
            continue
        u = intest[-1].group(1)
        trovati.append((m.start(), m.end(), m.group(1), "percentuale" if u == "%" else "per_mille"))
    trovati.sort()

    risultati = []
    fine_prec = 0
    for idx, (inizio, fine, numero, unita) in enumerate(trovati):
        prima_completa = testo[fine_prec:inizio]
        fine_prec = fine
        val = _valore(numero)
        if val is None or val > (1.2 if unita == "percentuale" else 12.0):
            continue
        # testo prima: dall'ultimo numero o dall'ultimo punto elenco
        elenchi = list(PUNTO_ELENCO.finditer(prima_completa))
        prima = prima_completa[elenchi[-1].start():] if elenchi else prima_completa
        # "Fabbricati rurali strumentali esente\nAliquota ridotta per abitazione principale ... 5 per mille":
        # "esente" a fine riga chiude la voce precedente della tabella
        chiuse = list(re.finditer(r"\besent[ei]\s*\n", prima, flags=re.IGNORECASE))
        if chiuse:
            prima = prima[chiuse[-1].end():]
        prima = prima[-350:]
        prossimo = trovati[idx + 1][0] if idx + 1 < len(trovati) else len(testo)
        dopo = testo[fine:min(prossimo, fine + 300)]
        dopo_el = PUNTO_ELENCO.search(dopo)
        if dopo_el:
            dopo = dopo[:dopo_el.start()]
        if prima.rstrip().endswith(("-", "−", "–")) and not elenchi:
            continue
        if LIMITE.search(prima[-90:]) or STATO_DOPO.search(testo[fine:fine + 60]):
            continue
        if (RIDUZIONE.search(prima[-60:]) and not (ALIQUOTA_PARI.search(prima[-80:]) and not ALIQUOTA_DI_LEGGE.search(prima[-80:]))) or RIDUZIONE_DOPO.search(testo[fine:fine + 40]):
            continue
        if INTERVALLO.search(re.sub(r"\s+", " ", testo[max(0, inizio - 60):inizio])):
            continue
        if LEGGE_DOPO.search(testo[fine:fine + 160]):
            continue
        if _tributo_precedente(testo, inizio) != "imu":
            continue
        # descrizione: il testo prima se descrive qualcosa, altrimenti quello dopo
        desc_prima = re.sub(r"\s+", " ", prima).strip()
        desc_dopo = re.sub(r"\s+", " ", dopo).strip()
        # "aliquota dello 0,76 per cento per i fabbricati...": la descrizione segue il numero
        # "pertinenze: aliquota pari al 6 (sei) per mille; fabbricati rurali ...": se subito dopo il numero la
        # voce si chiude (";" o "."), la descrizione è quella prima, non la voce successiva
        chiusa_subito = bool(re.match(r"\s*[;.]", testo[fine:fine + 5]))
        descrive_dopo = not chiusa_subito and bool(re.search(r"(?:aliquot\w*|misura)\s+(?:dell?[oa'’]?|pari\s+al?l?[oa'’]?|nella\s+misura\s+del|del)\s*$",
                                       desc_prima, flags=re.IGNORECASE))
        cat = categoria(desc_prima[-250:]) if len(LETTERE.findall(desc_prima)) >= 2 and not descrive_dopo else ""
        descr = desc_prima[-200:]
        if not cat:
            cat = categoria(desc_dopo[:250])
            descr = desc_dopo[:200] if cat else descr
        if not cat and descrive_dopo and len(LETTERE.findall(desc_prima)) >= 2:
            # "1) aree fabbricabili: aliquota pari al 8,6 per mille;": dopo il numero non c'è descrizione,
            # vale quella prima di "aliquota"
            cat = categoria(desc_prima[-250:])
        if not cat:
            continue
        risultati.append({
            "pos": inizio,
            "categoria_codice": cat,
            "descrizione_riga": descr,
            "aliquota_valore": val,
            "aliquota_raw": numero,
            "unita_misura": unita,
            "modalita_estrazione": "testo_libero",
        })
    return risultati


_DISPOSITIVO = re.compile(r"\n\s*(?:D\s*E\s*L\s*I\s*B\s*E\s*R\s*A|DELIBERA|delibera)\s*(?::|\n)")


# PDF con il font codificato male: il testo estratto ha i caratteri spostati di 29 posizioni
# ("&RPXQH GL %HOOLQ]DJR" = "Comune di Bellinzago"). Si decodifica riga per riga quando la versione
# decodificata contiene più parole italiane comuni dell'originale.
_PAROLE_COMUNI = re.compile(r"\b(?:di|del|della|delle|dei|che|il|la|le|per|con|comune|consiglio|aliquot\w*|anno|imposta|mille|cento)\b",
                            flags=re.IGNORECASE)


def _decodifica_spostata(riga: str) -> str:
    return "".join(chr(ord(c) + 29) if 1 <= ord(c) <= 93 and c not in " \n\r\t" else c for c in riga)


# parole che l'OCR di alcune scansioni spezza con uno spazio ("A liquota", "im m obili", "strum entale")
_PAROLE_DA_RIUNIRE = ["aliquota", "aliquote", "strumentale", "strumentali", "immobili", "immobiliare", "immobiliari",
                      "impresa", "comma", "commi", "comodato", "misura", "abitazione", "abitazioni", "fabbricati",
                      "fabbricabili", "edificabili", "catastale", "catastali", "categoria", "categorie", "terreni",
                      "agricoli", "produttivo", "produttivi", "ordinaria", "esclusione", "esenti", "massimo",
                      "pertinenze", "principale", "Municipale", "Propria", "permanga", "destinazione", "costruttrice"]
_RE_PAROLE_SPEZZATE = [(re.compile(r"\b" + " ?".join(re.escape(c) for c in p) + r"\b", flags=re.IGNORECASE), p)
                       for p in _PAROLE_DA_RIUNIRE]
_SEGNI_SPEZZATURA = re.compile(r"\bA liquot|\bim m obil|\bcom m [ai]\b|\bI\s?M U\b|\bm isura\b|\bstrum ental", flags=re.IGNORECASE)


def _ripara_ocr(testo: str) -> str:
    """Spazi messi dall'OCR dentro le parole e i numeri delle aliquote: "per m ille", "9, 90 per mille",
    "A liquota" (solo nei documenti dove succede spesso)."""
    testo = re.sub(r"\bm\s+ille\b", "mille", testo)
    testo = re.sub(r"\bc\s+ento\b", "cento", testo)
    if len(_SEGNI_SPEZZATURA.findall(testo)) >= 3:
        for regex, parola in _RE_PAROLE_SPEZZATE:
            testo = regex.sub(lambda m: m.group(0).replace(" ", ""), testo)
        testo = re.sub(r"\bI\s?M\s?U\b", "IMU", testo)
    return re.sub(r"(?<![\d.,])(\d{1,2}),\s(\d{1,2})(?=\s*(?:per\s*mille|per\s*cento|‰|%))", r"\1,\2", testo)


def normalizza_testo(testo: str) -> str:
    testo = _ripara_ocr(testo)
    # solo se nel documento il testo spostato prevale (parole comuni dopo la decodifica molto più numerose)
    if len(_PAROLE_COMUNI.findall(_decodifica_spostata(testo))) <= 3 * len(_PAROLE_COMUNI.findall(testo)) + 10:
        return testo
    righe = []
    for riga in testo.split("\n"):
        decodificata = _decodifica_spostata(riga)
        n_dec, n_orig = len(_PAROLE_COMUNI.findall(decodificata)), len(_PAROLE_COMUNI.findall(riga))
        # riga spostata: più parole comuni dopo la decodifica, o nessuna lettera minuscola leggibile prima
        if n_dec > n_orig or (n_dec == n_orig == 0 and not re.search(r"[a-z]{3}", riga)):
            riga = decodificata
        righe.append(riga)
    return "\n".join(righe)


# delibere TASI elencate dal MEF tra quelle IMU: l'oggetto parla di TASI e non di IMU
_OGGETTO = re.compile(r"oggetto\s*:?\s*(.{0,250})", flags=re.IGNORECASE | re.DOTALL)


def solo_tasi(testo: str) -> bool:
    m = _OGGETTO.search(testo[:6000])
    if not m:
        return False
    oggetto = m.group(1)
    return bool(re.search(r"\bTASI\b|servizi\s+indivisibili", oggetto, flags=re.IGNORECASE)) and not TRIBUTO_IMU.search(oggetto) \
        and not re.search(r"\bIUC\b|imposta\s+unica", oggetto, flags=re.IGNORECASE)


_CONFERMA = re.compile(
    r"conferm\w*\W+(?:\w+\W+){0,8}?aliquot\w*|aliquot\w*\W+(?:\w+\W+){0,6}?(?:sono|vengono|restano|si\s+intendono)?\s*confermat\w*|"
    r"aliquot\w*\W+(?:\w+\W+){0,6}?(?:invariat\w*|in\s+vigore\s+(?:nell|per\s+l)\W*anno\s+(?:precedente|\d{4}))",
    flags=re.IGNORECASE)


def conferma_aliquote_precedenti(testo: str) -> bool:
    """La delibera conferma le aliquote dell'anno prima senza riscriverle ("conferma aliquote IMU 2024",
    "di confermare per l'anno 2024 le aliquote approvate con delibera n. 13/2023"): valgono quelle già note."""
    testo = normalizza_testo(testo)
    m = _OGGETTO.search(testo[:6000])
    if m and _CONFERMA.search(m.group(1)):
        return True
    dispositivi = list(_DISPOSITIVO.finditer(testo))
    dispositivo = testo[dispositivi[-1].start():][:4000] if dispositivi else ""
    return bool(_CONFERMA.search(dispositivo))


def aliquote_da_testo(testo: str) -> List[Dict[str, Any]]:
    testo = normalizza_testo(testo)
    if solo_tasi(testo):
        return []
    dispositivi = list(_DISPOSITIVO.finditer(testo))

    def nel_dispositivo(candidati: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if dispositivi:
            dentro = [c for c in candidati if c["pos"] >= dispositivi[-1].start()]
            if dentro:
                return dentro
        return candidati

    candidati = nel_dispositivo(_candidati(testo))
    # tabelle senza unità: se il testo ha già dato aliquote, solo per le fattispecie che mancano
    da_tabella = nel_dispositivo(_candidati_tabella(testo))
    presenti = {c["categoria_codice"] for c in candidati}
    candidati = candidati + [c for c in da_tabella if c["categoria_codice"] not in presenti]
    risultati, visti = [], set()
    for c in candidati:
        chiave = (c["categoria_codice"], c["aliquota_valore"], c["unita_misura"])
        if chiave in visti:
            continue
        visti.add(chiave)
        c = dict(c)
        c.pop("pos")
        risultati.append(c)
    return risultati
