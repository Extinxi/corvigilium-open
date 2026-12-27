"""A messy sentence as short plain orders, which the ready commands then take. "Alright, hit start OBS whenever ready" is "open OBS".

The local model only rewrites here. What runs is a ready command with its own level and check, and only when its words are the owner's own."""
import json
import re

from apps import cards, names
from models import ollama
from . import when

ABOUT = re.compile(r"\b(?:open\w*|start\w*|launch\w*|bring|pull|go(?:ing)?|navigate|head|get|find|search\w*|look\w*|google|play\w*|put|watch|listen|skip|next|previous|last|song|track|music|video|volume|sound|audio|louder|quieter|mut\w+|unmut\w+|pause|resume"
                   r"|scroll\w*|page|tab|refresh|reload|back|timer|screenshot|lock|brightness|screen|desktop|minimi[sz]e|maximi[sz]e|close|vpn|settings)\b", re.I)
NOT = re.compile(r"\b(?:don(?:'|’)?t(?! mind| you\b| we\b| waste| worry| stop| ask)|do not|never(?! ?mind)|didn(?:'|’)?t|stop (?!the|it|this|my)\w+ing|not (?!sure)|(?:told|asked|said to|tells?|asks?|reminded) (?:me|us|him|her|them)|yesterday|last (?:night|week|year)|(?:when|whenever|if|once|after|before|until|while) (?:i|he|she|they|we)(?! ask)|later|tomorrow|tonight|might|should i|would be)\b", re.I)
HOW = """You rewrite what someone says to their PC as short plain orders, so that a program can carry them out. You never answer it.
Use these forms, with their own names and words:
open X | close X | search Y for X | search the web for X | play X on YouTube | play the playlist X | next song | previous song | pause the music | turn up the volume | turn down the volume | set the volume to N | mute the sound | unmute the sound
close this tab | go back a page | go forward a page | reload the page | scroll down | scroll up | set a timer for T | take a screenshot | lock the pc | show the desktop
X is a program, a website or the words to find. X, Y, N and T are copied from the sentence, and T has its unit, such as 5 minutes. One order for each thing they ask for, in their order, and nothing they didn't ask for.
Politeness, small talk, reasons and slips of the tongue around the order don't matter. "Can you", "could you" and "mind" are orders, not questions.
Give an empty list only when they ask to know something, tell a story, or want something with files, notes, the calendar or code, or anything else that has no form here.
"Mind getting Steam up and dropping the sound a notch?" is ["open Steam", "turn down the volume"].
"I feel like some jazz piano on YouTube, get it going" is ["play jazz piano on YouTube"].
"Head over to Reddit so I can look for desk setups" is ["search Reddit for desk setups"].
"Pop Notepad and Spotify open, will you, my hands are full" is ["open Notepad", "open Spotify"].
"Bring me to Netflix" is ["open Netflix"].
"Have a look on Google for bus routes" is ["search Google for bus routes"].
"The page is stuck, load it again" is ["reload the page"].
"What does Steam do?" is []."""
FORM = {"type": "object", "properties": {"orders": {"type": "array", "items": {"type": "string"}, "maxItems": 4}}, "required": ["orders"]}
FREE = {"open", "open_site", "search", "search_site", "search_videos", "play_video", "play_playlist"}  # their names and words are checked instead
SMALL = {"the", "this", "that", "for", "with", "turn", "set", "take", "show", "make", "down", "from"}


# The word that decides what an order does, and what people say for it. "I hate this tune, skip this song" once became the previous song.
MEANS = {"next": r"\b(?:next|skip\w*|another)\b", "previous": r"\b(?:previous|last|back|before|again)\b", "pause": r"\b(?:paus\w*|stop\w*)\b", "close": r"\b(?:clos\w*|shut|quit|exit|kill|get rid|end)\b", "reload": r"\b(?:reload\w*|refresh\w*|load\w*)\b",
         "back": r"\bback\b|\b(?:previous|last) page\b", "forward": r"\bforward\b", "unmute": r"\b(?:unmut\w*|back|on)\b", "mute": r"\b(?:mut\w*|silen\w*|off|kill)\b", "lock": r"\block\w*\b", "screenshot": r"\b(?:screen ?shots?|picture|capture)\b", "timer": r"\btimer\b",
         "up": r"\b(?:up|louder|raise|increase|higher)\b", "down": r"\b(?:down|quieter|lower\w*|decrease|drop\w*|reduce)\b", "desktop": r"\bdesktop\b"}


TOLD = re.compile(r"\W*(?:(?:so|well|and|but|yeah|oh|hey|corvus)\b\W*)*(?:(?:someone|somebody|everyone|nobody|he|she|they|my (?:\w+ )?(?:friends?|mom|mum|dad|brother|sister|teacher|mate|cousin|boss|parents)|the teacher)\b|(?:last (?:night|week|time|year)|yesterday|earlier today|the other day)\b"
                  r"|i (?:was(?! (?:just )?(?:wondering|hoping|thinking (?:you|we)))|were|had|went|opened|closed|played|searched|watched|heard|saw|used to|tried|never|always|usually|sometimes)\b)", re.I)


def only_told(text: str) -> bool:
    """"My friend plays lofi on YouTube all day" tells something. "My friend is here, so mute the sound" has an order in it."""
    from .free import ORDERS
    return bool(TOLD.match(text)) and not ORDERS.search(text) and not re.search(r"[,;.]\s*so\b|\b(?:can|could|will|would) you\b|\bplease\b|\bi (?:want|need)\b", text, re.I)


def fits(text: str) -> bool:
    """Whether a sentence looks like a messy order that is worth rewriting."""
    return 2 < len(text.split()) <= 25 and bool(ABOUT.search(text)) and not NOT.search(text) and not only_told(text)


def rewrite(model: str, text: str, context: int) -> list[str]:
    """The sentence as up to four plain orders from a local model, or [] when its answer can't be read."""
    session = ollama.Session(model, HOW, context)
    session.start()
    try:
        said = "".join(session.send(text, FORM, max_tokens=120, timeout=20))
        return [str(x).strip() for x in json.loads(said)["orders"]][:4]
    except (ValueError, KeyError, TypeError):
        return []


def own(match, order: str, text: str, last: str) -> bool:
    """Every name and word in the command is in the sentence, and so is a word for what it does."""
    given = set(re.findall(r"\w+", text.casefold()))
    given |= {str(n) for w, n in {**when.NUMBERS, **when.TENS}.items() if w in given}
    slots = [str(v) for k, v in match.slots.items() if v and k != "site"]
    if not all(set(re.findall(r"\w+", v.casefold())) <= given for v in slots):
        return False
    site = match.slots.get("site")
    if site and not (site in names.sites_in(text) or re.search(rf"\b{re.escape(str(site))}\b", text, re.I) or site == last or cards.plain(site) in cards.plain(text)):
        return False
    if match.command in FREE:
        return True
    if match.command != "volume_set" and any(not re.search(p, text, re.I) for w, p in MEANS.items() if re.search(rf"\b{w}\b", order, re.I)):
        return False
    taken = set(re.findall(r"\w+", " ".join(slots).casefold()))
    does = [w[:4] for w in re.findall(r"\w+", order.casefold()) if w not in SMALL | taken and len(w) > 2]
    return any(g.startswith(w) for w in does for g in given)
