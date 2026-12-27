"""What people call programs and sites. Plain lists, no AI.

Windows gives its own programs names in its own language, so the English and Norwegian ones are both here.
"""
import re

# The name in the Start menu (small letters) -> what else it is called.
PROGRAMS = {
    # Windows itself, in Norwegian and English
    "filutforsker": "file explorer, explorer, files, my files, windows explorer, utforsker",
    "file explorer": "explorer, files, my files, windows explorer",
    "innstillinger": "settings app, windows settings app",
    "kontrollpanel": "control panel",
    "oppgavebehandling": "task manager",
    "ledetekst": "command prompt, cmd, the command line",
    "utklippsverktøy": "snipping tool, snip, screen clipper, snip and sketch",
    "lydopptaker": "sound recorder, voice recorder, the recorder",
    "datamaskinbehandling": "computer management",
    "hendelsesliste": "event viewer",
    "tjenester": "services",
    "registerredigering": "registry editor, regedit, the registry",
    "tegnkart": "character map",
    "systeminformasjon": "system information, system info, msinfo",
    "systemkonfigurasjon": "system configuration, msconfig",
    "ressursovervåking": "resource monitor",
    "ytelsesmåler": "performance monitor",
    "diskopprydding": "disk cleanup, disk clean up",
    "defragmenter/optimaliser disk": "defrag, defragment, optimize drives",
    "forstørrelsesprogram": "magnifier",
    "skjermtastatur": "on screen keyboard, on-screen keyboard, screen keyboard",
    "skjermleser": "narrator",
    "taletilgang": "voice access",
    "direkteteksting": "live captions, captions",
    "telefonkobling": "phone link, your phone",
    "windows sikkerhet": "windows security, windows defender, defender, antivirus",
    "windows sikkerhetskopiering": "windows backup",
    "windows defender brannmur med avansert sikkerhet": "firewall, windows firewall",
    "windows minnediagnose": "memory diagnostic, windows memory diagnostic",
    "få hjelp": "get help",
    "kom i gang": "get started",
    "kjør": "run box, run dialog, run window",
    "oppgaveplanlegging": "task scheduler",
    "windows-verktøy": "windows tools, administrative tools",
    "tilkobling til eksternt skrivebord": "remote desktop, remote desktop connection",
    "trinnregistrering": "steps recorder",
    "gjenopprettingsstasjon": "recovery drive",
    "komponenttjenester": "component services",
    "kalkulator": "calculator",
    "kalender": "windows calendar",
    "kamera": "camera, camera app",
    "bilder": "photos, photos app",
    "klokke": "clock app",
    "værmelding": "weather app",
    "kart": "maps",
    "notisblokk": "notepad",
    "notepad": "notisblokk, note pad",
    "windows powershell": "powershell, power shell, the terminal, terminal",
    "microsoft store": "store, the store, app store, windows store",
    "game bar": "xbox game bar",
    "windows media player legacy": "windows media player, media player",
    # Office
    "word": "microsoft word, ms word",
    "excel": "microsoft excel, spreadsheets, x cell",
    "powerpoint": "microsoft powerpoint, power point, slides",
    "onenote": "one note, microsoft onenote",
    "outlook": "microsoft outlook, new outlook",
    "outlook (classic)": "classic outlook, old outlook",
    "microsoft teams": "teams, ms teams",
    "sticky notes (new)": "sticky notes, post its",
    "libreoffice": "libre office",
    "libreoffice writer": "writer",
    "libreoffice calc": "calc",
    "libreoffice impress": "impress",
    # games
    "roblox studio": "studio, the studio",
    "roblox player": "the roblox player",
    "marvel’s spider-man remastered": "spider-man, spiderman, spider man, marvel spider man",
    "marvel's spider-man remastered": "spider-man, spiderman, spider man, marvel spider man",
    "minecraft: java edition": "minecraft, java minecraft, minecraft launcher, mine craft",
    "lunar client": "lunar",
    "valorant": "valo, val, valorent",
    "riot client": "riot, riot games",
    "epic games launcher": "epic, epic games, epic launcher, fortnite launcher",
    "kovaak's": "kovaaks, kovacs, aim trainer",
    "bloodstrike": "blood strike",
    "hood warfare 2": "hood warfare",
    "cookie clicker": "cookies clicker",
    "curseforge": "curse forge",
    "finals.id companion app": "finals companion, finals id, finals app",
    "luatools": "lua tools",
    # tools
    "visual studio code": "vs code, vscode, vsc, code editor, v s code",
    "visual studio": "vs",
    "github desktop": "github app, git hub desktop, github",
    "git bash": "bash",
    "obs studio (64bit)": "obs, obs studio, o b s",
    "gigabyte control center": "gcc, control center, gigabyte",
    "gigabyte dynamic light": "dynamic light, rgb",
    "logitech g hub": "g hub, ghub, logitech, g-hub, gee hub",
    "steelseries gg": "steelseries, steel series, steelseries engine",
    "techpowerup gpu-z": "gpu-z, gpu z, gpuz",
    "display driver uninstaller": "ddu",
    "amd install manager": "amd, amd software",
    "wondershare filmora 15": "filmora, wondershare, film ora",
    "blender 5.3": "blender 3d",
    "godot 4.8": "godot engine, go dot",
    "chatgpt": "chat gpt, chat g p t, gpt, chatty",
    "claude": "cloud app, claude app, claude desktop, clode, cloude",
    "obsidian": "my vault app, obsidian app",
    "lively wallpaper": "lively, live wallpaper, the wallpaper app",
    "translucenttb": "translucent tb, translucent taskbar",
    "numark party mix mkii control panel": "numark, party mix, dj controller",
    "node.js": "node, node js",
    "idle (python 3.13 64-bit)": "idle, python idle",
    "python 3.13 (64-bit)": "python, python shell",
    "discord": "dis cord, disc cord",
    "steam": "steam app",
    "proton mail": "protonmail",
    "proton pass": "password manager, my passwords app",
    "corvigilium folder": "the corvigilium folder",
}
PROGRAMS = {name: [n.strip() for n in more.split(",")] for name, more in PROGRAMS.items()}

# Only opened when their whole name is said, never by a part of it.
QUIET = re.compile(r"^(?:install|enter|un|start gigabyte)|install\b.*tools|serial number|module docs|manuals?\b|testnet|recording manager|telemetry|\bx(?:64|86)(?:_|\b)|\(wow\)|^odbc"
                   r"|cert kit|software development kit|language preferences|command prompt for|powershell for|spreadsheet compare|feilsøkingsmodus|safe mode|debuggable|private browsing", re.I)
VERSION = re.compile(r"(?:\s+v?\d+(?:\.\d+)*|\s+\((?:\d\d-?bit|x64|new|classic)\))+$", re.I)

# Name -> address. Only the front pages, and none of them gets a word from the owner.
SITES = {
    "youtube": "youtube.com", "netflix": "netflix.com", "twitch": "twitch.tv", "github": "github.com", "reddit": "reddit.com", "wikipedia": "en.wikipedia.org",
    "claude": "claude.ai", "chatgpt": "chatgpt.com", "tiktok": "tiktok.com", "instagram": "instagram.com", "roblox website": "roblox.com", "yr": "yr.no", "nrk": "nrk.no", "vg": "vg.no",
    "claude academy": "academy.claude.com", "anthropic academy": "anthropic.skilljar.com", "claude code docs": "code.claude.com/docs", "claude status": "status.claude.com",
    "claude platform": "platform.claude.com", "anthropic": "anthropic.com", "gemini": "gemini.google.com", "perplexity": "perplexity.ai", "hugging face": "huggingface.co", "ollama library": "ollama.com/library",
    "google": "google.com", "gmail": "mail.google.com", "google drive": "drive.google.com", "google docs": "docs.google.com", "google maps": "google.com/maps", "google translate": "translate.google.com",
    "google calendar": "calendar.google.com", "youtube music": "music.youtube.com", "youtube studio": "studio.youtube.com", "youtube shorts": "youtube.com/shorts",
    "duckduckgo": "duckduckgo.com", "proton": "account.proton.me", "proton calendar": "calendar.proton.me",
    "spotify": "open.spotify.com", "soundcloud": "soundcloud.com", "audiomack": "audiomack.com", "genius": "genius.com",
    "hbo max": "hbomax.com", "disney plus": "disneyplus.com", "prime video": "primevideo.com", "crunchyroll": "crunchyroll.com", "tv 2": "tv2.no", "nrk tv": "tv.nrk.no", "imdb": "imdb.com",
    "x": "x.com", "bluesky": "bsky.app", "facebook": "facebook.com", "messenger": "messenger.com", "snapchat": "web.snapchat.com", "whatsapp": "web.whatsapp.com", "pinterest": "pinterest.com",
    "linkedin": "linkedin.com", "threads": "threads.com", "linktree": "linktr.ee",
    "roblox creator hub": "create.roblox.com", "roblox docs": "create.roblox.com/docs", "roblox devforum": "devforum.roblox.com", "itch": "itch.io", "steam store": "store.steampowered.com",
    "stack overflow": "stackoverflow.com", "windhawk": "windhawk.net", "figma website": "figma.com", "canva website": "canva.com", "speedtest": "speedtest.net", "monkeytype": "monkeytype.com",
    "amazon": "amazon.com", "finn": "finn.no", "komplett": "komplett.no", "prisjakt": "prisjakt.no", "vipps": "vipps.no", "store norske leksikon": "snl.no", "ordbokene": "ordbokene.no", "ndla": "ndla.no",
    "weather": "yr.no",
}
# Another way to say one of the sites above, also as speech writes it.
CALLED = {
    "claude academy": "cloud academy, claude's academy, claudes academy, cloude academy, clod academy, claude courses, my claude courses, the claude course, claude learning",
    "anthropic academy": "anthropic courses, entropic academy, skilljar",
    "claude code docs": "claude code documentation, claude docs", "x": "twitter", "genius": "genius lyrics", "youtube": "you tube, yt", "gmail": "g mail, google mail",
    "google maps": "maps", "google translate": "translate, translator", "speedtest": "speed test, internet speed test", "roblox creator hub": "creator hub, roblox create, creator dashboard",
    "roblox devforum": "dev forum, devforum", "roblox docs": "roblox documentation", "store norske leksikon": "snl, leksikon", "ordbokene": "ordbok, norwegian dictionary",
    "disney plus": "disney, disney+", "prime video": "amazon prime", "stack overflow": "stackoverflow", "hugging face": "huggingface", "hbo max": "hbo, max",
    "tv 2": "tv2", "youtube music": "yt music", "duckduckgo": "duck duck go", "weather": "the weather, weather forecast, the forecast, weather site", "itch": "itch io",
}


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w+ ]", " ", text.casefold().replace("’", "'").replace("'", "")).split())


_SITES = {_plain(n): n for n in SITES} | {_plain(n.strip()): site for site, more in CALLED.items() for n in more.split(",")}


def site(name: str) -> tuple[str, bool] | None:
    """(its name in SITES, whether "site" or "website" was said). None when it isn't one of them."""
    words = re.sub(r"^(?:(?:up|me|the|my|a|an|to)\s+)+", "", _plain(name))
    for w, sure in ((words, False), (re.sub(r" (?:web ?site|web ?page|site|page|homepage|in (?:the browser|zen))$", "", words), True)):
        if w in _SITES and (w != words or not sure):
            return _SITES[w], sure
    return None


# Where a site shows what it finds. Only the words of the search are sent.
FINDS = {"youtube": "https://www.youtube.com/results?search_query={}", "reddit": "https://www.reddit.com/search/?q={}", "wikipedia": "https://en.wikipedia.org/w/index.php?search={}", "github": "https://github.com/search?q={}",
         "twitch": "https://www.twitch.tv/search?term={}", "google": "https://www.google.com/search?q={}", "netflix": "https://www.netflix.com/search?q={}", "spotify": "https://open.spotify.com/search/{}", "amazon": "https://www.amazon.com/s?k={}",
         "stack overflow": "https://stackoverflow.com/search?q={}", "tiktok": "https://www.tiktok.com/search?q={}", "pinterest": "https://www.pinterest.com/search/pins/?q={}", "imdb": "https://www.imdb.com/find/?q={}",
         "steam store": "https://store.steampowered.com/search/?term={}", "duckduckgo": "https://duckduckgo.com/?q={}", "google maps": "https://www.google.com/maps/search/{}", "soundcloud": "https://soundcloud.com/search?q={}", "itch": "https://itch.io/search?q={}"}
_ANY = "|".join(re.escape(n) for n in sorted((n for n, site in _SITES.items() if site in FINDS and len(n) > 2), key=len, reverse=True))
_FIND_IN = [re.compile(p.replace("SITE", f"(?P<site>{_ANY})"), re.I) for p in (
    r"(?:search|look)(?: (?:up|for))+ (?P<x>.+?) (?:on|in|inside|at) (?:the )?SITE(?: website| site)?", r"search (?P<x>.+?) (?:on|in|inside) (?:the )?SITE(?: website| site)?",
    r"search (?:on |in |inside )?(?:the )?SITE (?:for|after) (?P<x>.+)", r"(?:.*\b)?(?:to|on|in|inside|into|open|up)\b (?:the )?SITE\b(?:(?! (?:and|then) ).)*?(?:,| and| then)+ (?:just |also |can you |could you )*(?:search(?: (?:up|for|on))*|look(?: (?:up|for|on))+) (?P<x>.+)",
    r"find (?P<x>.+) (?:on|in|inside) (?:the )?SITE(?: website| site)?", r"(?:.*\b)?(?:to|on|in|inside|into|open|up)\b (?:the )?SITE\b(?:(?! (?:and|then) ).)*?(?:,| and| then)+ (?:find|type(?: in)?|write|enter) (?P<x>.+)",
    r"(?:in|on|inside) (?:the )?SITE,? (?:search|look)(?: (?:up|for|on))+ (?P<x>.+)",
    r"(?!.*\b(?:don't|didn't|not|never|how|why|when|what|if|tried|searched|yesterday|did|was)\b).+\b(?:search|look)(?: (?:up|for))+ (?P<x>.+?) (?:on|in|inside) (?:the )?SITE")]


_PLACE = re.compile(rf"(?:,? (?:on|in|inside|at|into) (?:the )?(?:{_ANY})(?: website| site)?|,? (?:in|into|on) (?:the|its|their) (?:search ?)?(?:bar|box|field)|,? (?:over )?there|,? in there)+$", re.I)


def without_place(words: str) -> str:
    """The words to search for or play, without where: "Pokemon inside YouTube" is Pokemon."""
    return _PLACE.sub("", words.strip(" ,")).strip(" ,") or words.strip(" ,")


_CHAT = re.compile(rf"\b(?:on|in|inside) (?:the )?(?:{_ANY})\b|\b(?:ple+a+se+|pl[sz]+|dude|bro|bruh|mate|okay|ok|thanks|thank you|asap|just do it|hurry|because|cause|whatever|already|or else|dam+n?it|real quick|but|(?:can|could|will) (?:you|ya)|if you|i mean|i(?:'|’)?m)\b", re.I)


def chatty(words: str) -> bool:
    """Whether something besides the name or the search is left in the words. Then a ready command doesn't take them."""
    return bool(_CHAT.search(words))


_PLAY_IN = [re.compile(p, re.I) for p in (
    r"(?:play|put on|watch) (?:me )?(?P<x>.+?) (?:on|in|inside|from) youtube", r"(?:.*\b)?(?:to|on|in|inside|into|open|up)\b youtube\b(?:(?! (?:and|then) ).)*?(?:,| and| then)+ (?:just |also |can you |could you )*(?:play|put on|watch) (?P<x>.+)")]


def play_in(text: str) -> str | None:
    """The video of "open YouTube and play x". Not "the first one" or "that", which are on the page."""
    for p in _PLAY_IN:
        m = p.fullmatch(text)
        if m:
            x = without_place(m["x"])
            return None if re.match(r"(?:that .+ (?:thing|one|song|video)$|(?:the |a )?(?:first|second|third|next|top|last|random)\b|(?:it|that|this|something|one|them)$)", x, re.I) else x
    return None


def search_in(text: str) -> tuple[str, str] | None:
    """(the site, the words) of "go to Reddit and search up x", in a sentence without politeness round it."""
    for p in _FIND_IN:
        m = p.fullmatch(text)
        if m and not re.search(r"[.!?;]\s", m["x"]):
            site = _SITES[_plain(m["site"])]
            x = without_place(m["x"])  # "open YouTube and search for x inside YouTube"
            if re.search(r" (?:and|then) (?:then |also )?(?:open|click|press|play|close|go|scroll|tell|show|send|save|put|watch)\b", x, re.I):
                return None  # more than one thing to do
            return (site, x) if _plain(x) not in _SITES and x.casefold() not in ("it", "that", "this", "something") else None
    return None


def sites_in(text: str) -> list[str]:
    """The sites a sentence names, the longest name first. Names that are normal words don't count."""
    words = f" {_plain(text)} "
    return [_SITES[n] for n in sorted(_SITES, key=len, reverse=True) if len(n) > 3 and n not in NORMAL and f" {n} " in words]


NORMAL = {"maps", "translate", "translator", "weather", "the weather", "threads", "finn", "genius", "google", "amazon", "proton", "claude", "disney", "gemini", "messenger", "steam", "word", "words", "access", "excel", "store",
          "the store", "files", "my files", "services", "run", "writer", "studio", "the studio", "slides", "camera", "photos", "bash", "node", "code", "idle", "calc", "impress", "logitech", "captions", "settings", "outlook",
          "corvigilium", "terminal", "the terminal", "control center", "explorer", "gigabyte", "the registry", "handy", "liner", "wondershare", "cookies clicker", "spreadsheets"}
