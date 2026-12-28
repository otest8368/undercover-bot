# Bot Telegram Undercover

Le jeu Undercover dans un groupe Telegram, sans message privé.

## Lancer

1. Crée un bot avec `/newbot` chez [@BotFather](https://t.me/BotFather) et copie son token.
   Prends un bot à part : un même token ne peut pas servir à deux programmes en même temps.
2. Double-clique sur `lancer_undercover.command` et colle le token au premier lancement.
   Il est gardé dans le Trousseau du Mac.
3. Ajoute le bot à un groupe, puis tape `/undercover`.

Le bot fonctionne tant que la fenêtre reste ouverte. `Ctrl+C` pour l'arrêter.

## Ajouter des mots

Crée `mots_perso.txt` à côté du bot, une paire par ligne :

```
Bowbee/Sting
```

Ces paires s'ajoutent à celles de `MOTS`, dans `undercover_bot.py`, dès la partie suivante.

Une paire ne revient pas dans un groupe tant qu'il en reste d'autres. Pour remettre
l'historique à zéro, supprime `paires_jouees.json`.

## Pendant la partie

- `/indice` suivi du mot : proposer son indice. Le groupe ne le voit qu'après validation
  (Telegram doit être à jour).
- Mr. White éliminé répond au message du bot, ou utilise `/deviner`.
- Au vote, chacun voit son propre choix en rouge.

En cas de problème, le détail technique est dans `erreurs.log`.
