"""Les lieux d'une phrase : pièces, étages, « en bas » et « en haut »."""
import re

from .words import STOP, TYPE_OF, names_of, phrase_score, tok_match, tokens

# Façons de dire un même étage : « premier étage » et « 1er étage », « RDC » et « rez-de-chaussée »
ORDINALS = {w: n for n, ws in enumerate((
    "1er premier", "2e 2eme 2nd deuxieme second", "3e 3eme troisieme", "4e 4eme quatrieme", "5e 5eme cinquieme"), 1) for w in ws.split()}


def floor_tokens(toks):
    out = []
    for t in toks:
        out += ["rez", "chaussee"] if t == "rdc" else [str(ORDINALS.get(t, t))]
    return out


def floor_words(floor):
    """Les mots de chaque nom de l'étage."""
    names = [{t for t in floor_tokens(tokens(n)) if t not in STOP} for n in names_of(floor)]
    return [n for n in names if n]


def _find_floors(toks, areas, room_words):
    """Les étages nommés. « L'étage », sans numéro, désigne le seul étage dont le nom contient ce mot."""
    floors = {a["floor"]["id"]: a["floor"] for a in areas if a.get("floor")}
    # dans « la chambre 2 à l'étage », le 2 n'est pas un numéro d'étage
    near = [set(toks[max(0, i - 1):i + 2]) & {"etage", "niveau"} for i in range(len(toks))]
    said = floor_tokens([t for i, t in enumerate(toks) if near[i] or not t.isdigit()])
    free = [t for t in said if not any(tok_match(w, t) for w in room_words)]
    found = {}
    for fid, floor in floors.items():
        names = [n for n in floor_words(floor) if all(any(tok_match(w, t) for t in said) for w in n) and any(tok_match(w, t) for w in n for t in free)]
        if names:
            found[fid] = max(names, key=len)
    if not found and "etage" in free:
        at = said.index("etage")
        numbered = at and said[at - 1].isdigit() or at + 1 < len(said) and said[at + 1].isdigit()
        only = [fid for fid, floor in floors.items() if any("etage" in n for n in floor_words(floor))]
        return only if len(only) == 1 and not numbered else []
    return [fid for fid, words in found.items() if not any(words < other for other in found.values())]


# « tout en bas », « les volets du haut », mais ni « de haut en bas » ni « le haut-parleur »
STOREY = re.compile(r"(?<!haut )(?<!bas )\b(?:(d en|du|ceux d en|celles d en)|en) (bas|haut)\b(?! parleur)")
MOVES = re.compile(r"\b(re)?(mont|descend|baiss|abaiss|lev|met)(e|s|es|ez|er|re|ez|ons|tre|tez)?\b")


def storey_said(toks):
    """« bas » ou « haut » si la phrase désigne ainsi une partie de la maison, et non un sens : « descends le volet en bas »."""
    text = " ".join(toks)
    said = STOREY.search(text)
    if not said:
        return None
    types = {TYPE_OF.get(t) for t in toks} - {None}
    moves = MOVES.search(text) or ("cover" in types and not re.search(r"\b(ouvr|ouvert|ferm)", text))
    if moves and not said[1] and (types & {"cover", "media_player"} or not types):
        return None  # un sens, pas un lieu : « monte le son », « les volets en haut »
    return said[2]


def _level(floor):
    """Le niveau d'un étage, d'après son nom (0 pour le rez-de-chaussée), sinon d'après son réglage dans Home Assistant."""
    for words in floor_words(floor):
        if words & {"rez", "chaussee"}:
            return 0
        if words & {"sous", "cave"}:
            return -1
        if words & {"etage", "niveau"}:
            number = next((int(w) for w in words if w.isdigit()), None)
            if number is not None or "etage" in words:
                return 1 if number is None else number
    return floor.get("level")


def _storey_floors(storey, areas):
    """Le bas est le rez-de-chaussée, sans la cave ; le haut est tout ce qui est au-dessus. Rien si la maison ne le dit pas."""
    floors = {a["floor"]["id"]: a["floor"] for a in areas if a.get("floor")}
    levels = {fid: level for fid, floor in floors.items() if (level := _level(floor)) is not None and level >= 0}
    ground = min(levels.values(), default=0)
    if ground and len(set(levels.values())) < 2:
        ground = 0  # un seul étage connu, au-dessus du sol
    return [fid for fid, level in levels.items() if (level == ground if storey == "bas" else level > ground)]


def find_places(toks, areas):
    """Les pièces demandées, et l'étage s'il est nommé : (identifiants des pièces, nom de l'étage, étage laissé de côté)."""
    rooms = _find_rooms(toks, areas)
    named = {t for a in areas if a["id"] in rooms for n in names_of(a) for t in tokens(n) if t not in STOP}
    floors = _find_floors(toks, areas, named)
    storey = None if floors else storey_said(toks)
    if storey and storey not in named:
        floors = _storey_floors(storey, areas)
        if not floors and not rooms:
            return [], None, storey
    there = [a["id"] for a in areas if a.get("floor") and a["floor"]["id"] in floors]
    name = next((a["floor"]["name"] for a in areas if a["id"] in there), None)
    if not rooms:
        return there, name, None
    # « la chambre à l'étage » précise la pièce, « le salon et l'étage » demande les deux. Une pièce qui n'est pas à cet
    # étage est une contradiction : on garde la pièce, et l'étage est dit introuvable.
    if there and "et" in toks and not set(rooms) <= set(there):
        return rooms + [i for i in there if i not in rooms], name, None
    return rooms, None, name if there and not set(rooms) <= set(there) else None


def find_areas(toks, areas):
    return find_places(toks, areas)[0]


def _find_rooms(toks, areas):
    found = []
    for a in areas:
        for n in names_of(a):
            sc = phrase_score(n, toks)
            if sc >= 0.99 or (sc >= 0.85 and len(tokens(n)) == 1):
                found.append((sc, len(tokens(n)), a["id"], {t for t in tokens(n) if t not in STOP}))
                break
    if not found:
        return []
    # Les plus précises d'abord : dans « chambre d'amis », « chambre » ne désigne pas une autre pièce. Une pièce compte si
    # au moins un de ses mots ne sert pas déjà à une plus précise (« la chambre d'amis et la chambre », « ... et le salon »).
    found.sort(key=lambda x: (-x[1], -x[0]))
    kept, used = [], set()
    for f in found:
        at = {i for i, t in enumerate(toks) for w in f[3] if tok_match(w, t)}
        if at - used or any(f[3] == k[3] for k in kept):
            kept.append(f)
            own = [next((i for i in sorted(at - used) if tok_match(w, toks[i])), None) for w in f[3]]
            used |= {i for i in own if i is not None}
    best = max(f[0] for f in kept)
    return [f[2] for f in kept if f[0] >= best - 0.01]
