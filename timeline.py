"""The simulated world: what has happened by a given date, and what comes next.

REAL history: true events up to today's real date, then the AI invents the rest.
NEWS history: your FUTURE NEWS is the truth, and the AI invents around it from 2000 on.
"""
import calendar
import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
START = date(1999, 12, 31)
END = date(9999, 12, 31)
EVENTS_PER_STEP = 3

THEMES = {
    "near": ["a war or a revolution", "space travel", "a medical breakthrough gone wrong",
             "artificial intelligence demanding something", "a strange new fashion or fad",
             "a natural disaster", "a sport nobody has seen before", "a new religion",
             "money and jobs", "an unexplained discovery", "food", "a country splitting or "
             "merging", "animals", "a scandal around a world leader", "robots in daily life"],
    "middle": ["a city that is not on Earth", "a law about robots or uploaded minds",
               "a species created by people", "the end of an old nation", "immortality",
               "a signal from the stars", "a war fought without humans", "a lost technology",
               "the oceans or the climate being rebuilt", "a religion worshipping a machine",
               "children who are not quite human", "dreams or memories as merchandise"],
    "far": ["what humans have become", "a civilisation of machines", "a star or planet being "
            "moved or destroyed", "contact with an alien mind", "time or physics breaking",
            "the rediscovery of ancient Earth", "an empire of many worlds", "a language or "
            "art no 20th century person could understand", "the last of something",
            "a god-like intelligence making a decision", "a war between galaxies' colonies"],
}
TONE = {"near": "recognisable, but clearly changed and surprising",
        "middle": "strange and radically different from the 20th century",
        "far": "almost unrecognisable: post-human, alien and cosmic"}
COMMON = set("the and for are was were you your what who when how why did does has have had "
             "with that this from about most ever any happened tell".split())
RECENT = re.compile(r"\b(news|new|lately|latest|recent\w*|now|today|current\w*|"
                    r"these days|nowadays|going on)\b", re.I)
MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}


def pretty(day):
    return f"{calendar.month_name[day.month]} {day.day}, {day.year}"


def parse_date(text):
    """Understand 2050, 2050-06-01, 1.06.2050, June 1, 2050 and 1 June 2050."""
    text = text.strip()
    if match := re.fullmatch(r"(\d{4})", text):
        parts = int(match[1]), 1, 1
    elif match := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text):
        parts = int(match[1]), int(match[2]), int(match[3])
    elif match := re.fullmatch(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", text):
        parts = int(match[3]), int(match[2]), int(match[1])
    elif ((match := re.fullmatch(r"([A-Za-z]+) (\d{1,2}),? (\d{4})", text))
          and match[1].lower() in MONTHS):
        parts = int(match[3]), MONTHS[match[1].lower()], int(match[2])
    elif ((match := re.fullmatch(r"(\d{1,2}) ([A-Za-z]+),? (\d{4})", text))
          and match[2].lower() in MONTHS):
        parts = int(match[3]), MONTHS[match[2].lower()], int(match[1])
    else:
        raise ValueError("Write a date like 2050 or 2050-06-01.")
    day = date(*parts)
    if day < START:
        raise ValueError("The simulation starts on 1999-12-31.")
    return day


def dated_news(news):
    """Find the lines of the user's news that contain a date after 1999."""
    found = []
    month = "|".join(MONTHS)
    pattern = (rf"\d{{4}}-\d{{1,2}}-\d{{1,2}}|(?:{month}) \d{{1,2}},? \d{{4}}"
               rf"|\d{{1,2}} (?:{month}),? \d{{4}}|\b[2-9]\d{{3}}\b")
    for line in filter(None, map(str.strip, news.splitlines())):
        # "2 billion" or "300 people" are not years; a bare year follows in/by/since...
        for match in re.finditer(pattern, line, re.I):
            text = match[0]
            if text.isdigit() and match.start() and not re.search(
                    r"\b(in|by|since|until|of|year|from|w|roku)\s$",
                    line[:match.start()], re.I):
                continue
            try:
                found.append({"date": parse_date(text).isoformat(), "text": line,
                              "kind": "confirmed"})
                break
            except ValueError:
                continue
    return found


class Timeline:
    def __init__(self, path=HERE / "timeline.json", news="", today=None):
        self.path = Path(path)
        self.today = today or date.today()
        self.real = []
        for line in (HERE / "real_history.txt").read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                day, text = line.split("|", 1)
                self.real.append({"date": day.strip(), "text": text.strip(),
                                  "kind": "confirmed"})
        self.mode, self.now = "real", START
        self.worlds = {"real": self.blank("real"), "news": self.blank("news")}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self.mode, self.now = saved["mode"], date.fromisoformat(saved["now"])
            self.worlds = saved["worlds"]
        except FileNotFoundError:
            pass
        except (ValueError, KeyError):
            self.path.replace(self.path.with_suffix(".broken.json"))
        self.set_news(news)

    def blank(self, mode):
        """Invented events, and the last day whose history is already decided."""
        covered = self.today if mode == "real" else START
        return {"covered": covered.isoformat(), "events": []}

    def save(self):
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({"mode": self.mode, "now": self.now.isoformat(),
                                    "worlds": self.worlds}, indent=1,
                                   ensure_ascii=False), encoding="utf-8")
        temp.replace(self.path)

    def set_news(self, news):
        self.news, self.news_events = news, dated_news(news)

    @property
    def world(self):
        return self.worlds[self.mode]

    @property
    def covered(self):
        return date.fromisoformat(self.world["covered"])

    def reset_world(self):
        self.worlds[self.mode] = self.blank(self.mode)

    def events(self, until=None):
        """Everything that has happened up to a day (default: the simulated now)."""
        known = self.real if self.mode == "real" else self.news_events
        limit = (until or self.now).isoformat()
        return sorted((e for e in known + self.world["events"] if e["date"] <= limit),
                      key=lambda e: e["date"])

    def relevant(self, question, limit=14):
        """The events worth reminding the AI of before it answers this question.

        The model is small, so a short, well-chosen list works better than everything.
        """
        events = self.events()
        years = set(re.findall(r"\b\d{4}\b", question))
        same_year = [e for e in events if e["date"][:4] in years]
        if same_year:
            return same_year[-limit:]
        if RECENT.search(question):
            return events[-8:]
        words = set(re.findall(r"[^\W\d]{3,}", question.lower())) - COMMON
        score = lambda e: len(words & set(re.findall(r"[^\W\d]{3,}", e["text"].lower())))
        chosen = sorted(filter(score, events), key=score, reverse=True)[:limit // 2]
        chosen += [e for e in events[-4:] if e not in chosen]
        rest = [e for e in events if e not in chosen]
        later = [e for e in rest if e["kind"] == "invented"]
        if len(later) >= limit:      # far in the future, 2000-2026 is ancient history
            rest = later
        spare = min(limit - len(chosen), len(rest))
        if spare > 0:                # fill up with memories spread over all the years
            chosen += [rest[k * len(rest) // spare] for k in range(spare)]
        return sorted(chosen, key=lambda e: e["date"])

    # ---- Inventing the future ----
    def next_period(self, years):
        """The next undecided stretch of time, about this many years long."""
        start = self.covered + timedelta(days=1)
        last_year = min(start.year + max(1, years) - 1, END.year)
        if (last_year == start.year and start.month == 12 and last_year < END.year):
            last_year += 1           # don't invent a whole "year" for its last days
        return start, date(last_year, 12, 31)

    def prompt(self, start, end):
        distance = end.year - 2026
        era = "near" if distance < 60 else "middle" if distance < 600 else "far"
        story = [f"{e['date'][:4]}: {e['text']}"
                 for e in self.events(start - timedelta(days=1))]
        if len(story) > 24:          # keep some old history so the world has roots
            story = random.sample(story[:-16], 4) + story[-16:]
        due = [f"{e['date'][:4]}: {e['text']}" for e in self.news_events
               if self.mode == "news" and start.isoformat() <= e["date"] <= end.isoformat()]
        when = (str(start.year) if start.year == end.year
                else f"the years {start.year} to {end.year}")
        parts = []
        if self.mode == "news" and self.news:
            parts.append("Established truth of this world (never contradict it):\n" + self.news)
        parts.append("The story so far:\n" + ("\n".join(story) or "1999: An ordinary world."))
        if due:
            parts.append("Already known to happen in this period (do not repeat, but show "
                         "consequences):\n" + "\n".join(due))
        themes = random.sample(THEMES[era], EVENTS_PER_STEP)
        parts.append(
            f"Continue the timeline. Invent what happens in {when}. The world is now "
            f"{TONE[era]}. Write exactly {EVENTS_PER_STEP} lines, inspired by these ideas in "
            f"this order: {'; '.join(themes)}. Each line is one bold, specific event of at "
            "most 25 words, with invented names of people, places or things. Make at least "
            "one line a consequence of an earlier event. Never repeat or rephrase an earlier "
            "event. Start every line with its year and a colon, and do not write the idea.")
        return "\n\n".join(parts)

    def add_reply(self, reply, start, end):
        """Store the events the AI invented for a period. Returns how many were usable."""
        seen = {e["text"].lower() for e in self.events(end)}
        fresh = []
        for line in reply.splitlines():
            match = re.match(r"\W*(\d{4})\b[^:]{0,12}:[\s:.\-]*(\S.*)", line)
            if not match:
                continue
            text = match[2].strip(" *_#\"")
            if sum(ch.isupper() for ch in text) > len(text) / 2:
                text = text.lower()  # the model sometimes shouts whole headlines
            text = text[:1].upper() + text[1:]
            if len(text) < 15 or text.lower() in seen or len(fresh) >= EVENTS_PER_STEP:
                continue
            seen.add(text.lower())
            year = min(max(int(match[1]), start.year), end.year)
            first = max(start, date(year, 1, 1)).toordinal()
            last = min(end, date(year, 12, 31)).toordinal()
            fresh.append({"date": date.fromordinal(random.randint(first, last)).isoformat(),
                          "text": text, "kind": "invented"})
        if fresh:
            self.world["events"] += fresh
            self.world["covered"] = end.isoformat()
        return len(fresh)
