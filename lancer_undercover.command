#!/bin/zsh
# Lance undercover_bot.py. Le token est conservé dans le Trousseau du Mac, jamais dans ce fichier.
SERVICE="bot-undercover-telegram"
cd "${0:A:h}" || exit 1

if ! .venv/bin/python -c "import telegram, aiolimiter" 2>/dev/null; then
  echo "Première utilisation : installation en cours..."
  python3 -m venv .venv && .venv/bin/python -m pip install -q -r requirements.txt || exit 1
fi

while true; do
  if ! UNDERCOVER_TOKEN=$(security find-generic-password -a "$USER" -s "$SERVICE" -w 2>/dev/null); then
    echo "Colle le token du bot Undercover donné par @BotFather, puis Entrée."
    echo "Le Mac le demande deux fois. Rien ne s'affiche, c'est normal."
    security add-generic-password -U -a "$USER" -s "$SERVICE" -w || exit 1
    continue
  fi
  export UNDERCOVER_TOKEN
  echo "Démarrage du bot. Arrêt : Ctrl+C."
  caffeinate -i .venv/bin/python undercover_bot.py && break
  echo
  read -q "REP?Le bot s'est arrêté sur une erreur. Changer le token ? (y/n) " || break
  echo
  security delete-generic-password -a "$USER" -s "$SERVICE" >/dev/null
done
