"""Corvus speaks and hears only English.

That day the speech model wrote "Open YouTube" in Russian letters, and a local model answered in Russian.
"""
import re
import unicodedata

SMALL = set("the a an is are was were be been am i you he she it we they this that these those and or but if so to of in on at for from with by as not no yes do does did have has had can could will would should may"
            " what which who when where why how there here your my me him her them their its our one all some any more most just then than about into out up down now open done okay".split())
FOREIGN = set("jeg ikke og det er på som til av et har du kan ikkje hva når hvor skal vil deg meg eller din ditt ble ingen noe noen hvilken hvilke dette disse dag dagen kl ferdig ferdige dine mine samt seg også vi hvis denne mellom"
              " mange bare å alle ich du nicht und ist das der die ein eine für mit auf sie wir zu den dem kann sind haben wie wenn auch oder nein ja"
              " je ne pas et est le la les un une des vous nous pour avec dans que qui sur mais votre peux suis sont"
              " el los las una por para con que no es está usted yo tú pero cómo puedo como del al lo su"
              " il di che non per sono gli questo posso o os um uma não você eu em ao isso jag inte och det är att som för kan vad ska een het ik niet je van voor maar zijn kunt".split()) - SMALL
ANOTHER = re.compile(r"\btranslat\w*|\b(?:in|to|into|speak|say it in|word) (?:russian|norwegian|swedish|danish|german|french|spanish|italian|portuguese|dutch|polish|finnish|chinese|japanese|korean|arabic|latin|greek|turkish|hindi|ukrainian)\b"
                     r"|\b(?:russian|norwegian|swedish|danish|german|french|spanish|italian|chinese|japanese|korean|latin|greek) (?:word|sentence|text|for)\b|\bnynorsk\b|\bbokmål\b", re.I)


def other_letters(text: str) -> bool:
    """Whether it is mostly written in letters such as Russian, Greek or Chinese."""
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum("LATIN" not in unicodedata.name(c, "") for c in letters) > len(letters) * 0.25


def is_english(text: str) -> bool:
    """Names, titles and short words count as English. A Norwegian title inside an English answer is fine too."""
    if other_letters(text):
        return False
    words = re.findall(r"[^\W\d_]+", text.casefold())
    foreign, small = sum(w in FOREIGN for w in words), sum(w in SMALL for w in words)
    return foreign < 2 or foreign / len(words) < 0.15 or small > foreign
