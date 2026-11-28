# Fork personnel de Graphify

Ce dépôt isole les modifications personnelles de Graphify sans modifier l'outil
installé `graphifyy` ni son environnement.

- **Amont :** https://github.com/Graphify-Labs/graphify
- **Remote personnel :** https://github.com/aiandcivilization/graphify
- **Branche :** `personnel`
- **Version épinglée :** `0.9.65` (tag `v0.9.65`)
- **Commit épinglé :** `7ca736cf94cd2fe8564704e31aa0e9b9f6e04fc6`

## Premier patch prévu

Ajouter un extracteur Lean 4 pour indexer les symboles des fichiers `.lean`.
Le graphe actuel ignore 16 fichiers Lean ; ce premier patch doit rendre ces
symboles visibles dans Graphify.

## Utiliser le binaire installé sans le modifier

Le binaire installé reste indépendant de ce fork :

```bash
/home/ubuntu/.local/bin/graphify --version
```

Sortie vérifiée : `graphify 0.9.65`.

Pour l'exécuter sur un projet sans réinstaller ni patcher le binaire :

```bash
cd /chemin/vers/projet
/home/ubuntu/.local/bin/graphify . --code-only
```
