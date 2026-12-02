# SmartJson

**Du JSON pour de vrais objets Python.** SmartJson exporte les dataclasses, enums, dates,
décimaux, UUID et tes propres classes, puis relit le JSON dans les mêmes objets typés, guidé par tes
annotations de type. Zéro dépendance, entièrement typé, Python 3.9+. [English](README.md)

```python
import smartjson

texte = smartjson.dumps(commande, indent=2, naming="camel")
commande = smartjson.loads(texte, Commande, naming="camel")   # une vraie Commande, vraies dates et Decimal
```

## Installation

```sh
pip install smartjson
```

## Pourquoi

`json.dumps` s'arrête au premier `datetime`, et `json.loads` ne rend que des dicts imbriqués.
SmartJson comble ce manque sans t'obliger à modifier tes classes :

- **Aller-retour fidèle** : ce que tu exportes revient à l'identique, y compris les dataclasses
  imbriquées, `Optional`, `list[...]` et `dict[...]`.
- **Erreurs précises**, avec le chemin du problème : `$.items[1].item_id: expected an integer, got a
  string 'two'`.
- **Aucune classe de base imposée** : dataclasses, NamedTuple, TypedDict ou classes ordinaires.

## Écrire

```python
smartjson.dumps(commande, indent=2, naming="camel")
```

| Option | Effet |
|---|---|
| `naming` | nommage des champs : `"camel"`, `"pascal"`, `"snake"`, `"kebab"` ou une fonction |
| `omit_none` | omet les champs qui valent `None` |
| `allow_nan` | accepte `NaN` / `Infinity` (JSON invalide, refusé par défaut) |
| `schema` | valide d'abord les données produites |
| `indent`, `sort_keys`, `ensure_ascii` | comme `json.dumps` |

## Lire

```python
commande = smartjson.loads(texte, Commande, naming="camel")
utilisateurs = smartjson.loads(texte, list[Utilisateur])
```

Sans type, les objets deviennent des `JsonObject` : un vrai `dict` qu'on peut aussi lire avec des
points (`config.serveur.hote`). Les clés qui ne sont pas des identifiants Python restent accessibles
avec `config["x-debug"]`.

| Option | Effet |
|---|---|
| `extra="forbid"` | refuse les champs inconnus (par défaut, ils sont ignorés) |
| `strict=False` | accepte `"42"` pour un `int` |
| `schema` | valide d'abord les données lues |

**Fichiers.** `smartjson.dump(obj, "sortie/donnees.json")` crée les dossiers et écrit de façon
atomique : un plantage ne laisse jamais un fichier à moitié écrit. `smartjson.load(chemin, Classe)`
relit le fichier.

## Types pris en charge

| Python | JSON | Relu en |
|---|---|---|
| dataclass, NamedTuple, TypedDict, classe simple | objet | la même classe |
| `datetime`, `date`, `time` | chaîne ISO 8601 (fuseau horaire conservé) | le même type |
| `Decimal` | chaîne, sans perte de précision | `Decimal` |
| `UUID`, `Path` | chaîne | `UUID`, `Path` |
| `Enum` | sa valeur | le membre |
| `timedelta` | nombre de secondes | `timedelta` |
| `bytes` | chaîne base64 | `bytes` |
| `set`, `tuple`, `deque` | tableau | le conteneur annoté |
| `Optional`, `Union`, `Literal` | la valeur | le premier type qui convient |

## Tes propres types et options de champs

```python
@smartjson.encoder(Argent)
def argent_vers_json(a):
    return f"{a.montant} {a.devise}"

@smartjson.decoder(Argent)
def argent_depuis_json(texte):
    montant, devise = texte.split()
    return Argent(Decimal(montant), devise)

@dataclass
class Compte:
    titulaire: str
    solde: Argent
    cle_api: str = smartjson.field(exclude=True, default="")   # jamais écrit
    iban: str = smartjson.field(alias="IBAN", default="")      # clé JSON personnalisée
```

## Validation

`smartjson.validate(donnees, Commande)` vérifie que les données se lisent comme une `Commande`.
`smartjson.validate(donnees, schema)` accepte aussi le format de schéma de la 2.x (`type`, `required`,
`schema`, `item_type`, `item_schema`, plus `enum` et `nullable`).

## Ligne de commande

```sh
smartjson format donnees.json --sort-keys      # -i réécrit le fichier
smartjson validate *.json --schema schema.json
smartjson get donnees.json 'users[0].name' --raw
smartjson convert donnees.json --naming camel -o sortie.json
```

## Migrer depuis la 2.x

La classe `SmartJson` fonctionne toujours, avec un `DeprecationWarning`, et sa sortie ne change pas.
Les nouvelles fonctions corrigent ses défauts :

| 2.x (classe `SmartJson`) | 3.0 (`dumps` / `loads`) |
|---|---|
| `None` écrit `""` | `null` |
| objet enveloppé dans `{"NomDeClasse": {...}}` | l'objet lui-même |
| dates relues comme chaînes | vrais `datetime` / `date` |
| `toObject` renvoie un `_KObject` non typé | ta classe, ou un `JsonObject` |
| dépend de `six`, annonce Python 2.7 mais n'y fonctionne pas | aucune dépendance, Python 3.9+ |

```python
# 2.x                                       # 3.0
SmartJson(obj).serialize(pretty=True)       smartjson.dumps(obj, indent=2)
SmartJson().toObject(texte)                 smartjson.loads(texte, Classe)
```

## Soutenir

Si SmartJson te fait gagner du temps, tu peux soutenir mon travail sur
[Patreon](https://www.patreon.com/koffijoel).

## Licence

[MIT](LICENSE), par [Koffi Joel](https://github.com/koffijoel).
