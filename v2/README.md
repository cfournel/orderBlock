# OrderBlock v2

Branche de recherche + EA. Rien ici ne modifie la v1.

- `research/hcc.py` : lit les fichiers `.hcc` de MT5 (M1) sans terminal. Le premier enregistrement de chaque bloc est la bougie du jour, il faut l'écarter, sinon le test voit le futur.
- `research/obgen.py` : détection d'order blocks en unités d'ATR, simulation des trades sur M1, et témoin `placebo` (mêmes zones placées au hasard).
- `research/wf.py`, `research/cnn.py` : LightGBM et réseau de neurones, validation chronologique.
- `research/v1pattern.py` : le motif brut de la v1 dans le même simulateur.
- `research/dip.py`, `research/ibs.py`, `research/holdout.py` : règle journalière sur indices.
- `research/run.sh script.py` : lance un script de recherche avec un plafond de 4 Go de mémoire et une priorité basse. À utiliser toujours.
- `research/leads.py` (01-20), `ml.py` et `ml2.py` (21-29), `leads2.py` (30-46), `leads3.py` (47-54), `night.py` (55-66), `ml3.py` (67), `us.py` (68-72), `orb.py` (73-74) : les 74 pistes, `vision.py` : le modèle visuel.
- `research/luck.py` : le meilleur score que la chance seule donnerait sur l'ensemble des pistes. `final.py`, `tester_split.py` : contrôles par période et par marché.
- `ea/OrderBlockV2.mq5` : l'EA. Module A, achat des creux journaliers sur indices US (actif). Module B, cassure des 30 premières minutes (coupé). Aucun ordre réel tant que `InpAllowLive=false`.
- `mt5run.py compile` / `mt5run.py test 2025.01.01 2026.12.31 4 nom` : compile et teste sur un profil sans EA, trading automatique coupé, puis restaure la configuration du terminal. Refuse de démarrer si MT5 tourne déjà.

Démo : `demo/ob2-demo.service` fait tourner l'EA dans un second MT5 (`/mnt/data/.mt5demo`, dossier Wine à part). `systemctl --user status|stop|start ob2-demo`. L'EA n'envoie d'ordre que sur un compte démo (`InpAllowReal=false`). Chaque transaction est ajoutée à `MQL5/Files/ob2_journal.csv` de ce second MT5, avec le numéro de compte, pour garder la suite si la démo change.

Résultats :

- Un order block touché ne fait pas mieux qu'une zone placée au hasard, et aucun modèle ne les trie de façon rentable.
- Sur 74 pistes, aucune ne dépasse nettement ce que donnerait la chance (p = 0,46 pour la meilleure).
- Module A au testeur : 413 trades et 83,5 % gagnants sur 2021-2025 (PF 1,34), puis 82 % en 2026 (PF 1,39), mais PF 0,30 d'août à décembre 2026. La règle d'origine échoue sur 11 autres indices.
- Module A avec limite d'indices simultanés ou sans achat les jours d'annonce (`research/filters.py`, pistes 75-82) : aucun gain, options laissées coupées.
- Module C, mouvement de la journée sur indices US (`research/intra.py`, piste 93, coupé par défaut) : 9,0 % par an et 10,2 % de baisse maximale au testeur sur 2021-2026, 39 % de gagnants. Chaque année positive, mais p = 0,31 après correction pour 99 pistes et échec sur les indices européens sauf GER40, à peine positif.
- IA pour écarter les mauvais trades du module C (`research/meta.py`, `meta_robust.py`, `meta_fair.py`, pistes 100-102) : arbres et linéaire n'aident pas. Réseau de neurones, 60 réseaux moyennés, 20 % des trades écartés : 8,5 %/an pour 7,1 % de baisse, contre 7,7 % et 10,7 % sans IA. Indice faible, pas une preuve : l'avantage fond à 30 %, les trades écartés n'étaient perdants que 2 années sur 5, p corrigé 0,23. Pas ajouté à la démo.
- Suivi à blanc sur la démo (`research/shadow.py`, `demo/ob2-shadow.timer`) : le réseau est figé depuis le 31/12/2026 avant le premier trade (`demo/shadow_choice.json` : 60 réseaux, 20 % écartés, seuil et empreinte du modèle). `bash run.sh shadow.py log` (depuis `research/`) note dans `data/shadow_log.csv` ce qu'il aurait écarté, pour tous les jours pas encore notés. Il est lancé chaque matin à 7 h 30 par `demo/ob2-shadow.timer`. Il ne lit que des fichiers, l'EA n'en dépend pas.
- Bilan hebdomadaire de la démo (`research/weekly.py`, lecture seule) : résultats par règle, baisse, prix d'entrée comparés aux cours, avis du réseau, séances manquées parce que le PC était éteint.
- 100 € avec les lots de la démo (`research/small.py`, module C, testeur 2021-2026) : compte perdu en 30 jours dans 63 % des départs, 82 % en un an. Presque jamais à partir de 1 000 € (2 % en un an).
- Tendance tenue plusieurs semaines (`research/trend.py`, pistes 83-92) : les frais de nuit mangent le gain.
- Module B : PF 1,15 sur 2021-2025, puis 0,93 en 2026.
