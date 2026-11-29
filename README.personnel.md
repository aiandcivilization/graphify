# Fork personnel de Graphify

Ce dépôt isole les modifications personnelles de Graphify sans modifier l'outil
installé `graphifyy` ni son environnement.

- **Amont :** https://github.com/Graphify-Labs/graphify
- **Remote personnel :** https://github.com/aiandcivilization/graphify
- **Branche :** `personnel`
- **Version de base :** `0.9.123` (tag `v0.9.123`)
- **Commit de base :** `5d962d2d`
- **Version installée :** `0.9.123` (édition editable du fork, extra `sql`)

## Patches personnels

1. **Extracteur Lean 4** — `graphify/extractors/lean.py`.
   Indexe les déclarations `def`/`theorem`/`lemma`/`structure`/`class`/
   `inductive`/`instance`/`axiom`/`opaque`, les namespaces, les imports, les
   clauses `extends` et les références locales. Aucune dépendance native : le
   fichier est scanné après masquage des commentaires imbriqués et des chaînes.
2. **Tables SQL comme symboles** — `graphify/extractors/sql.py`.
   Les tables, vues, index, routines, triggers et packages portent un `type`
   explicite. Une table porte aussi `metadata.columns` (nom, type, nullabilité,
   clé primaire, référence), pour que le schéma soit interrogeable sans noyer
   le graphe sous des nœuds de colonnes.

Tests associés : `tests/test_lean_extractor.py` et
`tests/test_sql_cross_file_tables.py`. Les lancer avec la commande de test
approuvée du dépôt (le workspace peut interdire `pytest`).

## Synchroniser avec l'amont

La stratégie et les commandes sont dans la skill
`~/.god-tier-cli/skills/external-tool-forking/SKILL.md`.

Résumé pour ce dépôt :

```bash
git fetch --tags upstream
git switch personnel
git merge --no-ff "$(git describe --tags --abbrev=0 upstream/main)"
# puis la commande de test approuvée du dépôt
```

Résoudre un conflit en gardant les deux intentions, puis relancer les tests
Lean/SQL et un smoke test `graphify extract --code-only`.

## Utiliser l'outil installé

Le fork est installé en editable, avec l'extra SQL :

```bash
uv tool install --editable "/home/ubuntu/graphify-perso[sql]" --force
graphify --version
```

Sortie vérifiée : `graphify 0.9.123`.

Pour revenir au paquet amont sans les patches :

```bash
uv tool install graphifyy==0.9.123 --force
```

Pour l'exécuter sur un projet sans réinstaller :

```bash
cd /chemin/vers/projet
graphify . --code-only
```
