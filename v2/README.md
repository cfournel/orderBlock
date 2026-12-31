# OrderBlock v2

Branche de recherche + EA. Rien ici ne modifie la v1.

- `research/hcc.py` : lit les fichiers `.hcc` de MT5 (M1) sans terminal. Le premier enregistrement de chaque bloc est la bougie du jour, il faut l'écarter, sinon le test voit le futur.
- `research/obgen.py` : détection d'order blocks en unités d'ATR, simulation des trades sur M1, et témoin `placebo` (mêmes zones placées au hasard).
- `research/wf.py`, `research/cnn.py` : LightGBM et réseau de neurones, validation chronologique.
- `research/v1pattern.py` : le motif brut de la v1 dans le même simulateur.
- `research/dip.py`, `research/ibs.py`, `research/holdout.py` : règle journalière sur indices.
- `ea/OrderBlockV2.mq5` : l'EA. Aucun ordre réel tant que `InpAllowLive=false`.
- `mt5run.py compile` / `mt5run.py test 2025.01.01 2026.12.31 4 nom` : compile et teste sur un profil sans EA, trading automatique coupé, puis restaure la configuration du terminal. Refuse de démarrer si MT5 tourne déjà.

Résultat principal : un order block touché ne fait pas mieux qu'une zone placée au hasard (M15, H1, H4, D1), et aucun modèle ne les trie de façon rentable.
La règle journalière sur indices gagne environ 70 % de ses trades, mais août-décembre 2026 est perdant.
