# Bot Telegram Undercover

Le jeu Undercover dans un groupe Telegram, sans message privé.

## Lancer

1. Crée un bot avec `/newbot` chez [@BotFather](https://t.me/BotFather) et copie son token.
   Prends un bot à part : un même token ne peut pas servir à deux programmes en même temps.
2. Double-clique sur `lancer_undercover.command` et colle le token au premier lancement.
   Il est gardé dans le Trousseau du Mac.
3. Ajoute le bot à un groupe, puis tape `/undercover`.

Le bot fonctionne tant que la fenêtre reste ouverte. `Ctrl+C` pour l'arrêter.

## Modifier les mots

Les paires sont dans `PAIRES`, en haut de `undercover_bot.py`. Relance le bot après une modification.
