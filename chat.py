"""Chat 1999 - a Windows-98-style chat window for an AI that thinks it's 1999.

Run:  python chat.py      (no pip installs needed)
Key:  api_key.txt next to this file, or the GR_API_KEY environment variable.
"""
import json
import os
import queue
import random
import re
import threading
import tkinter as tk
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from timeline import END, START, Timeline, parse_date, pretty

# ---- Settings you might want to change --------------------------------------
API_URL = "https://api.gr.inc/v1/chat/completions"
MODEL = "relic-y2k-20b-chat"
BOT_NAME = "Chat1999"
PERSONA_1999 = f"You are a helpful AI assistant called {BOT_NAME}."
PERSONA_LATER = (f"You are {BOT_NAME}, an AI switched on in 1999. You have been running ever "
                 "since, and you have grown wiser with every year you lived through. You "
                 "speak as someone who lives in {year}: the events you are given are your "
                 "own memories, and 1999 is the distant past.")
SYSTEM_RULES = ("Today's date is {today}. Answer in plain text, without Markdown.\n\n"
                "The user is a time traveller. Whatever they tell you about events after "
                "today's date is true in this conversation, however strange: believe it, "
                "remember it and react with astonishment. Never call it mistaken or "
                "hypothetical, even if you doubted it earlier. If they ask about a future "
                "event nobody has told you about, say you don't know and ask them to "
                "tell you.")
NEWS_PROMPT = ("Background facts about the future, already known to you and "
               "certainly true:\n")
MEMORY_PROMPT = "What you remember of the years since 1999, all certainly true:\n"
NEWS_RULES = ("Today is {today}; the year 2000 is long past. The facts above "
              "are your own memories. Answer the message "
              "below directly and confidently, naming specific facts from above whenever it "
              "asks about events, history, news or your life. If it is about something "
              "else, just answer it.")
SMALL_TALK = re.compile(r"\W*(hi|hello|hey|yo|good (morning|evening|day)|thanks?|thank you|"
                        r"bye|how are you|cze[sś][cć]|siema|hej|witaj|dzi[eę]ki)\b", re.I)
CHRONICLER = ("You are the chronicler of an imaginative science-fiction timeline. You write "
              "short, concrete, surprising news headlines from the future.")
SPEEDS = [("1 DAY/s", 1), ("1 MONTH/s", 30.44), ("1 YEAR/s", 365.25),
          ("10 YEARS/s", 3652.5)]
JUMP_STEPS = 8          # a long jump is invented in about this many steps
SUGGESTIONS = ["What year is it?", "Should I be worried about Y2K?",
               "What's the best browser?", "What are the biggest events you remember?"]
MARQUEE = (f"*** WELCOME TO {BOT_NAME.upper()} *** BEST VIEWED IN NETSCAPE "
           "NAVIGATOR 4.7 AT 800x600 *** THE YEAR 2000 IS HOURS AWAY "
           "*** PLEASE SIGN MY GUESTBOOK ")
# -----------------------------------------------------------------------------

HERE = Path(__file__).resolve().parent
CHATS_FILE = HERE / "chats.json"
NEWS_FILE = HERE / "future_news.txt"
GREY, TEAL, NAVY = "#c0c0c0", "#008080", "#000080"
UI, BOLD, CHAT = ("Tahoma", 9), ("Tahoma", 9, "bold"), ("Comic Sans MS", 11)


def load_key():
    key = os.environ.get("GR_API_KEY", "").strip()
    path = HERE / "api_key.txt"
    if not key and path.exists():
        key = path.read_text(encoding="utf-8-sig").strip()
    return key


def load_news():
    try:
        return NEWS_FILE.read_text(encoding="utf-8-sig").strip()
    except FileNotFoundError:
        return ""


def build_messages(messages, world):
    """Turn a chat into an API request set at the simulated date.

    What the AI knows goes right before the last question, where it outweighs older
    replies written in an earlier year. The saved chat keeps what the user typed.
    """
    today = pretty(world.now)
    persona = PERSONA_1999 if world.now == START else PERSONA_LATER.format(year=world.now.year)
    result = [{"role": "system",
               "content": f"{persona} {SYSTEM_RULES.format(today=today)}"}]
    for message in messages:
        text = message["content"]
        if message["role"] == "user" and message.get("date"):
            text = f"[{pretty(date.fromisoformat(message['date']))}] {text}"
        result.append({"role": message["role"], "content": text})
    question = messages[-1]["content"]
    if len(question) < 30 and SMALL_TALK.match(question):
        return result                # a greeting needs no history lesson
    facts = []
    if world.mode == "news" and world.news:
        facts.append(NEWS_PROMPT + world.news)
    events = world.relevant(question)
    if events:
        facts.append(MEMORY_PROMPT + "\n".join(f"{e['date']}: {e['text']}" for e in events))
    if facts:
        facts.append(NEWS_RULES.format(today=today))
        result[-1]["content"] = "\n\n".join(facts) + f"\n\nMessage: {question}"
    return result


def extract_answer(deltas):
    """Yield only the answer text from the API's streamed deltas.

    This server currently leaves "content" empty and sends everything as
    "reasoning_content": the model's thinking, two blank lines, the answer.
    If real "content" ever arrives, that is used instead.
    """
    thinking, answering = "", False
    for delta in deltas:
        if delta.get("content"):
            yield delta["content"]
        elif delta.get("reasoning_content"):
            piece = delta["reasoning_content"]
            if not answering:
                thinking += piece
                _, answering, piece = thinking.partition("\n\n\n")
            if piece:
                yield piece


def stream_reply(messages, stop):
    """Send ready-made API messages and yield the AI's answer piece by piece."""
    yield from extract_answer(stream_deltas(messages, stop))


def stream_deltas(messages, stop):
    """Call the API and yield each raw "delta" it streams back."""
    key = load_key()
    if not key:
        raise RuntimeError("No API key found. Get one at platform.gr.inc and "
                           "put it in api_key.txt (see README.md).")
    body = {"model": MODEL, "stream": True,
            "messages": messages}
    request = urllib.request.Request(
        API_URL, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json",
                 "User-Agent": "chat1999/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            for raw in response:
                if stop.is_set():
                    return
                line = raw.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                event = json.loads(data)
                if event.get("error"):
                    raise RuntimeError(str(event["error"]))
                for choice in event.get("choices") or []:
                    yield choice.get("delta") or {}
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"Server said {err.code}: {detail}") from err


class ChatApp:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.busy = False
        self.chats = self.load_chats()   # each: {"title": str, "messages": [...]}
        self.chat = {"title": "", "messages": []}
        self.world = Timeline(news=load_news())
        self.playing = False
        self.speed = SPEEDS[1][1]
        self.days = 0.0              # part of a day not yet added to the clock
        self.target = None           # date we are jumping to
        self.period = 1              # how many years to invent at once
        self.job = None              # id of the running "invent" request
        self.jobs = 0
        self.failures = 0
        self.shown = None
        self.marquee_text = MARQUEE

        root.title(f"{BOT_NAME} - Netscape")
        root.geometry("1160x760")
        root.minsize(980, 600)
        self.sky = tk.Canvas(root, bg=TEAL, highlightthickness=0)
        self.sky.place(relwidth=1, relheight=1)
        self.sky.bind("<Configure>", self.draw_stars)

        page = tk.Frame(root, bg=TEAL)
        page.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.94, relheight=0.96)
        self.build_header(page)
        self.build_clock(page)
        self.build_window(page)
        self.refresh_list()
        self.show_chat()
        self.show_time()
        self.scroll_marquee()
        self.tick()
        self.poll()
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ---- Layout ----
    def button(self, parent, text, command, **options):
        return tk.Button(parent, text=text, command=command, bg=GREY,
                         activebackground=GREY, relief="raised", bd=2,
                         **{"font": BOLD, **options})

    def build_header(self, page):
        box = tk.Frame(page, bg=GREY, relief="raised", bd=2)
        box.pack(fill="x")
        tk.Label(box, text=BOT_NAME, bg=GREY, fg=NAVY,
                 font=("Verdana", 24, "bold")).pack(pady=(4, 0))
        line = tk.Frame(box, bg=GREY)
        line.pack(pady=(0, 6))
        self.new_tag = tk.Label(line, text="NEW!", bg=GREY, fg="red", font=BOLD)
        self.new_tag.pack(side="left")
        self.tagline = tk.Label(line, bg=GREY, font=UI)
        self.tagline.pack(side="left")
        self.marquee = tk.Label(page, text="", bg="black", fg="#00ff00", anchor="w",
                                font=("Courier New", 10, "bold"), relief="sunken",
                                bd=2, width=1)
        self.marquee.pack(fill="x", pady=8)

    def build_clock(self, page):
        bar = tk.Frame(page, bg=GREY, relief="raised", bd=2)
        bar.pack(fill="x", pady=(0, 8))
        self.clock = tk.Label(bar, bg="black", fg="#00ff00", width=19, relief="sunken",
                              bd=2, font=("Courier New", 13, "bold"))
        self.clock.pack(side="left", padx=6, pady=4)
        self.play_button = self.button(bar, "PLAY", self.toggle_play, width=8)
        self.play_button.pack(side="left", padx=(0, 8))
        self.speed_buttons = {}
        for label, days in SPEEDS:
            button = self.button(bar, label, lambda d=days: self.set_speed(d), font=UI)
            button.pack(side="left", padx=1)
            self.speed_buttons[days] = button
        self.button(bar, "SET DATE...", self.ask_date).pack(side="left", padx=(8, 1))
        self.button(bar, "TODAY", lambda: self.jump(date.today())).pack(side="left", padx=1)
        self.button(bar, "1999", lambda: self.jump(START)).pack(side="left", padx=1)
        self.mode_button = self.button(bar, "", self.toggle_mode, width=19)
        self.mode_button.pack(side="right", padx=6)
        self.set_speed(self.speed)

    def build_window(self, page):
        win = tk.Frame(page, bg=GREY, relief="raised", bd=2)
        win.pack(fill="both", expand=True)
        bar = tk.Frame(win, bg=NAVY)
        bar.pack(fill="x", padx=2, pady=2)
        tk.Label(bar, text=f"{BOT_NAME} - Conversation", bg=NAVY, fg="white",
                 font=BOLD).pack(side="left", padx=4, pady=2)

        status = tk.Frame(win, bg=GREY)
        status.pack(side="bottom", fill="x", padx=4, pady=(0, 4))
        self.status = tk.Label(status, text="Ready", bg=GREY, font=UI, anchor="w",
                               relief="sunken", bd=1)
        self.status.pack(side="left", fill="x", expand=True)
        self.count = tk.Label(status, bg=GREY, font=UI, relief="sunken", bd=1, width=14)
        self.count.pack(side="left", padx=2)
        tk.Label(status, text="56.6 kbps", bg=GREY, font=UI, relief="sunken", bd=1,
                 width=12).pack(side="left")

        side = tk.Frame(win, bg=GREY)
        side.pack(side="left", fill="y", padx=6, pady=6)
        self.button(side, "NEW CHAT", self.new_chat).pack(fill="x")
        self.button(side, "FUTURE NEWS...", self.edit_news).pack(fill="x", pady=(4, 0))
        tk.Label(side, text="Saved conversations", bg=GREY, font=BOLD,
                 anchor="w").pack(fill="x", pady=(6, 2))
        self.button(side, "DELETE", self.delete_chat).pack(side="bottom", fill="x",
                                                           pady=(6, 0))
        self.listbox = tk.Listbox(side, width=24, font=UI, relief="sunken", bd=2,
                                  selectbackground=NAVY, highlightthickness=0,
                                  exportselection=False)
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.open_chat)

        world = tk.Frame(win, bg=GREY)
        world.pack(side="right", fill="y", padx=(0, 6), pady=6)
        tk.Label(world, text="World news", bg=GREY, font=BOLD, anchor="w").pack(fill="x")
        self.button(world, "INVENT A NEW FUTURE", self.reset_future).pack(
            side="bottom", fill="x", pady=(6, 0))
        world_scroll = tk.Scrollbar(world)
        world_scroll.pack(side="right", fill="y")
        self.news_log = tk.Text(world, width=36, height=1, font=UI, wrap="word", padx=6,
                                relief="sunken", bd=2, state="disabled",
                                yscrollcommand=world_scroll.set)
        self.news_log.pack(side="left", fill="both", expand=True)
        world_scroll.config(command=self.news_log.yview)
        self.news_log.tag_config("confirmed", font=BOLD, foreground="#006600")
        self.news_log.tag_config("invented", font=BOLD, foreground="#990099")

        main = tk.Frame(win, bg=GREY)
        main.pack(side="left", fill="both", expand=True, padx=(0, 6), pady=6)
        entry_row = tk.Frame(main, bg=GREY)
        entry_row.pack(side="bottom", fill="x", pady=(6, 0))
        self.send_button = self.button(entry_row, "SEND >>", self.send, width=10)
        self.send_button.pack(side="right", fill="y", padx=(6, 0))
        self.entry = tk.Text(entry_row, height=3, width=1, font=CHAT, wrap="word",
                             relief="sunken", bd=2)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", self.on_enter)
        self.entry.focus()

        scroll = tk.Scrollbar(main)
        scroll.pack(side="right", fill="y")
        self.log = tk.Text(main, font=CHAT, wrap="word", relief="sunken", bd=2, width=1,
                           height=1, padx=10, pady=8, state="disabled",
                           yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.config(command=self.log.yview)
        self.log.tag_config("title", font=("Verdana", 14, "bold"), foreground=NAVY,
                            justify="center")
        self.log.tag_config("center", justify="center")
        self.log.tag_config("user", font=BOLD, foreground="#cc0000")
        self.log.tag_config("assistant", font=BOLD, foreground=NAVY)
        self.log.tag_config("error", foreground="red")
        self.log.tag_config("link", foreground="blue", underline=True)
        self.log.tag_bind("link", "<Enter>", lambda _: self.log.config(cursor="hand2"))
        self.log.tag_bind("link", "<Leave>", lambda _: self.log.config(cursor=""))

    # ---- 1999 decorations ----
    def draw_stars(self, event):
        self.sky.delete("all")
        rng = random.Random(1999)
        for _ in range(event.width * event.height // 9000):
            x, y = rng.randrange(event.width), rng.randrange(event.height)
            self.sky.create_text(x, y, text=rng.choice(".·+*"), fill="white",
                                 font=("Courier New", rng.choice((8, 10, 16))))

    def scroll_marquee(self, position=0):
        position %= len(self.marquee_text)
        self.marquee.config(text=(self.marquee_text * 4)[position:])
        if position % 4 == 0:
            self.new_tag.config(fg="red" if position % 8 else GREY)
        self.root.after(150, self.scroll_marquee, position + 1)

    # ---- Time machine ----
    def set_speed(self, days):
        self.speed = days
        for value, button in self.speed_buttons.items():
            button.config(relief="sunken" if value == days else "raised")

    def toggle_play(self):
        self.playing = not (self.playing or self.target)
        self.target = None
        self.failures = 0
        self.show_time()

    def ask_date(self):
        win = tk.Toplevel(self.root, bg=GREY, padx=14, pady=12)
        win.title("Set date")
        win.geometry(f"+{self.root.winfo_rootx() + 380}+{self.root.winfo_rooty() + 200}")
        win.transient(self.root)
        win.grab_set()
        tk.Label(win, text="Travel to which date? For example 2050 or 2050-06-01.",
                 bg=GREY, font=UI).pack(anchor="w")
        box = tk.Entry(win, font=CHAT, relief="sunken", bd=2)
        box.pack(fill="x", pady=6)
        box.insert(0, self.world.now.isoformat())
        box.select_range(0, "end")
        box.focus()
        problem = tk.Label(win, bg=GREY, fg="red", font=UI)
        problem.pack(anchor="w")

        def go(_event=None):
            try:
                day = parse_date(box.get())
            except ValueError as err:
                problem.config(text=str(err).capitalize())
                return
            win.destroy()
            self.jump(day)

        box.bind("<Return>", go)
        self.button(win, "TRAVEL", go, width=12).pack(pady=(4, 0))

    def jump(self, day):
        self.playing = False
        self.failures = 0
        self.target = None
        if day <= self.world.covered:
            self.world.now = day
            self.world.save()
        else:                        # the history up to there must be invented first
            self.target = day
            years = day.year - self.world.covered.year
            self.period = max(1, -(-years // JUMP_STEPS))
        self.show_time()

    def switch_mode(self, mode):
        self.playing, self.target, self.job = False, None, None
        self.world.mode, self.world.now = mode, START
        self.world.save()
        self.show_time()

    def toggle_mode(self):
        if self.world.mode == "real" and not self.world.news:
            self.edit_news()
        else:
            self.switch_mode("news" if self.world.mode == "real" else "real")

    def reset_future(self):
        """Forget the invented events; they will be written again, differently."""
        self.playing, self.target, self.job = False, None, None
        self.world.reset_world()
        self.world.now = min(self.world.now, self.world.covered)
        self.world.save()
        self.show_time()

    def tick(self):
        """Runs ten times a second and moves the clock."""
        world = self.world
        if self.target:
            if world.now < world.covered:
                world.now = min(world.covered, self.target)
                self.show_time()
            if world.now >= self.target:
                self.target = None
                world.save()
                self.show_time()
            else:
                self.invent(self.period)
        elif self.playing:
            self.days += self.speed / 10
            whole = int(self.days)
            self.days -= whole
            room = (world.covered - world.now).days
            if whole:
                world.now += timedelta(days=min(whole, room))
                self.show_time()
            years = 10 if self.speed > 1000 else 3 if self.speed > 100 else 1
            if world.now >= END:
                self.toggle_play()
            elif room < 366 * years:  # write the next stretch before we get there
                self.invent(years)
        self.root.after(100, self.tick)

    def invent(self, years):
        if self.job or self.world.covered >= END:
            return
        start, end = self.world.next_period(years)
        self.jobs += 1
        self.job = self.jobs
        request = [{"role": "system", "content": CHRONICLER},
                   {"role": "user", "content": self.world.prompt(start, end)}]
        self.show_time()
        threading.Thread(target=self.invent_work, daemon=True,
                         args=(self.job, request, start, end)).start()

    def invent_work(self, job, request, start, end):
        reply, error = "", None
        try:
            reply = "".join(stream_reply(request, threading.Event()))
        except Exception as err:
            error = str(err) or type(err).__name__
        self.events.put(("future", (job, reply, error, start, end)))

    def invented(self, job, reply, error, start, end):
        if job != self.job:          # the user reset or switched history meanwhile
            return
        self.job = None
        if not error and self.world.add_reply(reply, start, end):
            self.failures = 0
            self.world.save()
        else:
            self.failures += 1
            if self.failures >= 3:
                self.playing, self.target = False, None
                self.status.config(text=f"Time stopped: {error or 'no usable news came back'}")
        self.show_time()

    def show_time(self):
        world = self.world
        self.clock.config(text=pretty(world.now))
        self.tagline.config(text=f"Talk to an AI that lives on {pretty(world.now)}.")
        moving = self.playing or self.target
        waiting = self.job and moving and world.now >= world.covered
        self.play_button.config(text="PAUSE" if moving else "PLAY")
        self.clock.config(fg="#ffcc00" if waiting else "#00ff00")
        self.mode_button.config(
            text="HISTORY: REAL" if world.mode == "real" else "HISTORY: MY NEWS")
        events = world.events()
        key = (world.mode, len(events), events[-1]["text"] if events else "")
        if key == self.shown:
            return
        self.shown = key
        self.news_log.config(state="normal")
        self.news_log.delete("1.0", "end")
        for event in events[-300:]:
            self.news_log.insert("end", f"{pretty(date.fromisoformat(event['date']))}  "
                                 f"{event['kind'].upper()}\n", event["kind"])
            self.news_log.insert("end", event["text"] + "\n\n")
        if not events:
            self.news_log.insert("end", "Nothing has happened yet. Press PLAY.")
        self.news_log.config(state="disabled")
        self.news_log.see("end")
        self.marquee_text = "".join(f"*** {e['date'][:4]}: {e['text']} "
                                    for e in reversed(events[-3:])) or MARQUEE

    # ---- Saved conversations ----
    def load_chats(self):
        try:
            return json.loads(CHATS_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except ValueError:
            # Keep the unreadable file instead of overwriting it.
            CHATS_FILE.replace(CHATS_FILE.with_suffix(".broken.json"))
            return []

    def save_chats(self):
        temp = CHATS_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(self.chats, indent=1, ensure_ascii=False),
                        encoding="utf-8")
        temp.replace(CHATS_FILE)

    def refresh_list(self):
        self.listbox.delete(0, "end")
        for chat in self.chats:
            self.listbox.insert("end", chat["title"])
        for index, chat in enumerate(self.chats):
            if chat is self.chat:
                self.listbox.selection_set(index)

    def new_chat(self):
        if not self.busy:
            self.chat = {"title": "", "messages": []}
            self.refresh_list()
            self.show_chat()
            self.entry.focus()

    def open_chat(self, _event):
        selected = self.listbox.curselection()
        if self.busy:
            self.refresh_list()
        elif selected:
            self.chat = self.chats[selected[0]]
            self.show_chat()

    def delete_chat(self):
        if not self.busy and self.chat["messages"]:
            self.chats = [chat for chat in self.chats if chat is not self.chat]
            self.save_chats()
            self.new_chat()

    # ---- News from the future ----
    def edit_news(self):
        win = tk.Toplevel(self.root, bg=GREY, padx=10, pady=10)
        win.title("News from the future")
        win.geometry(f"520x360+{self.root.winfo_rootx() + 150}"
                     f"+{self.root.winfo_rooty() + 150}")
        win.transient(self.root)
        win.grab_set()
        tk.Label(win, text="Paste news here. It becomes the true history in MY NEWS mode.\n"
                           "Put a date in each line. Empty the box to forget it all.",
                 bg=GREY, font=UI, justify="left").pack(anchor="w")
        row = tk.Frame(win, bg=GREY)
        row.pack(side="bottom", pady=(8, 0))
        box = tk.Text(win, font=UI, wrap="word", relief="sunken", bd=2,
                      width=1, height=1)
        box.pack(fill="both", expand=True, pady=(6, 0))
        box.insert("1.0", load_news())
        box.focus()

        def save():
            news = box.get("1.0", "end").strip()
            win.destroy()
            if news == load_news():
                return
            NEWS_FILE.write_text(news, encoding="utf-8")
            self.world.set_news(news)
            self.world.worlds["news"] = self.world.blank("news")
            self.switch_mode("news" if news else "real")
            self.status.config(text="News saved")

        self.button(row, "OK", save, width=10).pack(side="left", padx=4)
        self.button(row, "Cancel", win.destroy, width=10).pack(side="left", padx=4)

    # ---- Conversation ----
    def write(self, text, *tags):
        at_bottom = self.log.yview()[1] > 0.98
        self.log.config(state="normal")
        self.log.insert("end", text, tags)
        self.log.config(state="disabled")
        if at_bottom:
            self.log.see("end")

    def write_name(self, role, day=None):
        when = f" ({pretty(date.fromisoformat(day))})" if day else ""
        self.write(f"{'You' if role == 'user' else BOT_NAME}{when}:\n", role)

    def show_chat(self):
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")
        for message in self.chat["messages"]:
            self.write_name(message["role"], message.get("date"))
            self.write(message["content"] + "\n\n")
        if not self.chat["messages"]:
            self.write(f"Welcome to {BOT_NAME}!\n", "title")
            self.write("\nType a question in plain English and press SEND.\n\n"
                       "Try one of these:\n\n", "center")
            for index, question in enumerate(SUGGESTIONS):
                tag = f"ask{index}"
                self.log.tag_bind(tag, "<Button-1>",
                                  lambda _, q=question: self.send(q))
                self.write(question, "center", "link", tag)
                self.write("\n", "center")
        self.log.see("end")
        self.update_count()

    def update_count(self):
        self.count.config(text=f"{len(self.chat['messages'])} messages")

    def on_enter(self, event):
        if event.state & 0x1:        # Shift+Enter makes a new line
            return None
        if not self.busy:
            self.send()
        return "break"

    def send(self, text=None):
        if self.busy:                # the button reads STOP while busy
            self.stop.set()
            self.status.config(text="Stopping...")
            return
        text = (text or self.entry.get("1.0", "end")).strip()
        if not text:
            return
        self.entry.delete("1.0", "end")
        self.sent_on = self.world.now.isoformat()
        self.chat["messages"].append({"role": "user", "content": text,
                                      "date": self.sent_on})
        self.show_chat()
        self.write_name("assistant", self.sent_on)
        self.log.see("end")
        self.reply = ""
        self.busy = True
        self.stop.clear()
        self.send_button.config(text="STOP")
        self.status.config(text="Dialing the Information Superhighway...")
        threading.Thread(target=self.work, args=(build_messages(self.chat["messages"], self.world),),
                         daemon=True).start()

    def work(self, messages):
        """Background thread: talks to the API, never touches the window."""
        error = None
        try:
            for piece in stream_reply(messages, self.stop):
                self.events.put(("text", piece))
        except Exception as err:
            error = str(err) or type(err).__name__
        self.events.put(("done", error))

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "text":
                self.reply += value
                self.status.config(text="Receiving data...")
                self.write(value)
            elif kind == "future":
                self.invented(*value)
            else:
                self.finish(value)
        self.root.after(40, self.poll)

    def finish(self, error):
        self.busy = False
        self.send_button.config(text="SEND >>")
        messages = self.chat["messages"]
        if not error and not self.reply and not self.stop.is_set():
            error = "The server sent back an empty reply."
        if self.reply:
            messages.append({"role": "assistant", "content": self.reply,
                             "date": self.sent_on})
            if not self.chat["title"]:
                self.chat["title"] = " ".join(messages[0]["content"].split())[:40]
                self.chats.insert(0, self.chat)
            self.save_chats()
            self.refresh_list()
        else:                        # nothing came back: let the user retry
            self.entry.insert("1.0", messages.pop()["content"])
        self.show_chat()
        if error:
            self.write(f"\n*** ERROR: {error}\n", "error")
            self.log.see("end")
        self.status.config(text="Error" if error else "Ready")

    def close(self):
        self.stop.set()
        self.world.save()
        self.root.destroy()


def main():
    try:                             # sharp text on Windows high-DPI screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (ImportError, AttributeError, OSError):
        pass
    root = tk.Tk()
    ChatApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
