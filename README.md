# Chat1999

A Windows-98-style desktop chat with an AI that thinks it's December 31, 1999. Press **PLAY** and time starts moving: the AI lives through real history up to today, then invents the future on its own.

![Chat1999 in the year 2500](screenshot.png)

**[Polski poniżej](#po-polsku)** · Inspired by [ChatY2K](https://chaty2k.com) and uses the same company's model. This is a fan project, not affiliated with General Reasoning.

## Quick start

You need [Python 3](https://www.python.org/downloads/) (nothing else to install) and your own API key.

```
git clone https://github.com/Raxu14/chat1999.git
cd chat1999
python chat.py
```

## How to get an API key

1. Go to [platform.gr.inc](https://platform.gr.inc/) and click **Get an API key**. Sign in or create an account.
2. Open [API keys](https://platform.gr.inc/keys) and create a key. It starts with `or_`. Copy it right away and keep it somewhere safe.
3. Open [Billing](https://platform.gr.inc/billing) and add credits. Usage is prepaid and charged per token. The [model's release page](https://gr.inc/releases/relic) listed $0.10 per million input tokens and $0.30 per million output tokens in December 2026; check the current price.
4. In the project folder, next to `chat.py`, create a file called `api_key.txt` and paste only the key into it. On Windows, make sure it isn't saved as `api_key.txt.txt`.

You can set the `GR_API_KEY` environment variable instead of making the file.

**Never share your key or commit it.** Anyone who has it can spend your credits. `api_key.txt` is already in `.gitignore`. If a key leaks, delete it on the API keys page and make a new one.

| Error | What to do |
|---|---|
| `No API key found` | `api_key.txt` is missing, empty or in the wrong folder |
| `Server said 401` | The key is wrong. Copy it again, without spaces or quotes |

## Features

- **Time machine:** play, pause, four speeds, or jump to any date from 1999 to 9999.
- **World news:** green *CONFIRMED* events are real (from `real_history.txt`, which you can edit); purple *INVENTED* ones are made up by the AI.
- **INVENT A NEW FUTURE:** throws the invented future away so the AI writes another.
- **FUTURE NEWS / MY NEWS:** write your own alternate history and the AI builds a world around it.
- **Saved conversations**, stored only on your computer. Messages are sent to the General Reasoning API to get replies.

Inventing the future uses tokens for as long as time is running, so don't leave PLAY on. The model is small and experimental: it makes mistakes, and everything marked *INVENTED* is fiction.

---

## Po polsku

Czat w stylu Windows 98 z AI, które myśli, że jest 31 grudnia 1999. Po kliknięciu **PLAY** czas rusza: AI poznaje prawdziwą historię aż do dziś, a potem samo wymyśla przyszłość.

### Uruchomienie

Potrzebujesz [Pythona 3](https://www.python.org/downloads/) i własnego klucza API. Pobierz projekt (**Code → Download ZIP** albo `git clone`), dodaj klucz i wpisz w folderze projektu:

```
python chat.py
```

### Jak zdobyć klucz API

1. Wejdź na [platform.gr.inc](https://platform.gr.inc/) i kliknij **Get an API key**. Zaloguj się albo załóż konto.
2. Otwórz [API keys](https://platform.gr.inc/keys) i utwórz klucz. Zaczyna się od `or_`. Od razu go skopiuj i zachowaj w bezpiecznym miejscu.
3. Otwórz [Billing](https://platform.gr.inc/billing) i doładuj konto. Usługa jest przedpłacona i rozliczana za tokeny. W grudniu 2026 [strona modelu](https://gr.inc/releases/relic) podawała 0,10 USD za milion tokenów wejściowych i 0,30 USD za milion wyjściowych; sprawdź aktualną cenę.
4. W folderze projektu, obok `chat.py`, utwórz plik `api_key.txt` i wklej do niego sam klucz. W Windows sprawdź, czy plik nie nazywa się `api_key.txt.txt`.

Zamiast pliku możesz ustawić zmienną środowiskową `GR_API_KEY`.

**Nikomu nie pokazuj klucza i nie wrzucaj go na GitHuba.** Kto go ma, może wydawać Twoje środki. `api_key.txt` jest już w `.gitignore`. Jeśli klucz wycieknie, usuń go na stronie API keys i utwórz nowy.

Błąd `No API key found` oznacza, że pliku brakuje, jest pusty albo leży w złym folderze. `Server said 401` oznacza zły klucz.
