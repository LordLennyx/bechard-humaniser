"""English language pack.

Everything a detector calls "AI vocabulary" lives here, together with the
human-sounding alternatives the engine may swap in.

Conventions
-----------
* Replacement lists are *ordered by naturalness*, not randomness; the engine
  still scores every candidate before committing to one.
* An empty string ``""`` in a replacement list means "delete this outright" -
  the single most effective move for filler phrases.
* Patterns are matched case-insensitively; the engine restores the original
  capitalisation of the first character.
"""

from __future__ import annotations

CODE = "en"
NAME = "English"

# ---------------------------------------------------------------------------
# 1. Filler / throat-clearing phrases.  LLMs emit these constantly; humans
#    almost never do.  Deleting them raises perplexity and cuts the fingerprint
#    at the same time.
# ---------------------------------------------------------------------------
FILLER_PHRASES: dict[str, list[str]] = {
    r"it (?:is|'s) (?:important|essential|crucial|vital|worth) to (?:note|remember|understand|mention|recognize|consider) that": ["", "note that", "remember,"],
    r"it (?:is|'s) (?:important|essential|crucial|vital|worth) (?:noting|remembering|mentioning|considering) that": ["", "note that", "keep in mind,"],
    r"it should be noted that": ["", "note that"],
    r"it (?:is|'s) worth (?:noting|mentioning) that": ["", "worth saying,"],
    r"one (?:of the )?(?:key|important|crucial|main) (?:thing|point|aspect)s? to (?:note|remember|consider) is that": ["", "the point is,"],
    r"in (?:today|todays|today's) (?:rapidly |fast[- ]paced |ever[- ]changing )?(?:world|society|digital age|landscape|environment|climate|market|economy|business environment)": ["", "these days", "right now", "lately"],
    r"in the (?:modern|digital|current) (?:era|age|world|landscape)": ["", "these days", "now"],
    r"in the (?:ever-|rapidly )?(?:evolving|changing|shifting) (?:world|landscape|field) of": ["in", "in"],
    r"when it comes to": ["with", "for", "in", "as for"],
    r"in terms of": ["for", "in", "as for", "regarding"],
    r"with (?:regard|respect) to": ["about", "for", "on"],
    r"in the (?:context|realm|world|domain|sphere|arena) of": ["in", "in", "within"],
    r"as (?:we|you) (?:can see|have seen|move forward|delve deeper|explore)": [""],
    r"it (?:is|'s) clear that": ["", "clearly,"],
    r"needless to say,?": [""],
    r"at the end of the day,?": ["", "in the end,"],
    r"first and foremost,?": ["first,", "first off,", ""],
    r"last but not least,?": ["last,", "finally,", ""],
    r"in (?:conclusion|summary|closing)": ["", "so", "all told"],
    r"to (?:sum up|summarize|conclude|wrap up)": ["", "so", "in short"],
    r"in a nutshell": ["in short", "put simply", ""],
    r"all in all": ["overall", "", "on balance"],
    r"that (?:being|said) said,?": ["still,", "even so,", "but"],
    r"having said that,?": ["still,", "even so,", "but"],
    r"in this (?:article|post|guide|section|paper|chapter),? (?:we(?:'ll| will)?|I(?:'ll| will)?) (?:explore|discuss|examine|look at|dive into|delve into|cover)": ["this covers", "here is", ""],
    r"let(?:'s| us) (?:dive|delve|jump|dig) (?:in|into|deeper)": ["", "here goes"],
    r"without further ado": [""],
    r"the (?:key|main|important) takeaway (?:here )?is": ["the point is", "what matters is"],
    r"whether you(?:'re| are) a[^,.]{0,40},": [""],
    r"in order to": ["to"],
    r"due to the fact that": ["because", "since"],
    r"despite the fact that": ["although", "even though"],
    r"a (?:wide|broad) (?:range|array|variety) of": ["many", "lots of", "all kinds of", "plenty of"],
    r"a (?:myriad|plethora|multitude) of": ["many", "lots of", "no shortage of"],
    r"a (?:significant|substantial|considerable) (?:number|amount) of": ["many", "a lot of", "plenty of"],
    r"plays? an? (?:crucial|vital|key|important|significant|pivotal|central) role in": ["is central to", "matters for", "is key to"],
    r"serves? as an? (?:important|key|crucial|vital)": ["is a", "works as a"],
    r"stands? as an? (?:testament|example|reminder) to": ["shows", "stands as a reminder of"],
    r"is a testament to": ["shows", "says a lot about"],
    r"sheds? light on": ["explains", "clarifies", "shows"],
    r"paves? the way for": ["opens up", "leads to", "sets up"],
    r"bridges? the gap between": ["connects", "links"],
    r"at the forefront of": ["leading", "ahead in", "out front in"],
    r"the world of": ["", ""],
    r"navigate the (?:complexities|challenges|landscape|intricacies) of": ["handle", "work through", "deal with"],
    r"unlock(?:ing)? the (?:potential|power|secrets) of": ["get more out of", "make use of"],
    r"embark(?:ing)? on a journey": ["start", "get going"],
    r"delve (?:in)?to": ["look at", "get into", "dig into", "examine"],
    r"dive (?:deep )?into": ["look at", "get into", "dig into"],
    r"take a (?:deep )?dive into": ["look closely at", "dig into"],
    r"shine a (?:spot)?light on": ["highlight", "point out"],
    r"in the (?:grand )?scheme of things": ["overall", ""],
    r"more often than not": ["usually", "most of the time"],
    r"time and (?:time )?again": ["repeatedly", "over and over"],
    r"by (?:understanding|leveraging|harnessing|embracing)": ["by using", "by working with"],
    r"this (?:article|guide|post) (?:will )?(?:explore|examine|cover|discuss)": ["this covers", "here is"],
    r"as (?:previously|already) (?:mentioned|noted|discussed|stated)": ["as I said", "again,", ""],
    r"for (?:all )?intents and purposes": ["basically", "effectively"],
    r"the fact of the matter is": ["the truth is", "really,"],
    r"there (?:is|are) no (?:denying|doubt) that": ["clearly", "obviously"],
    r"one (?:could|might|may) (?:argue|say) that": ["arguably", "you could say"],
    r"it (?:goes|stands) (?:without saying|to reason) that": [""],
}

# ---------------------------------------------------------------------------
# 2. Single-word "AI tells".  Weight = how strongly the word marks AI prose.
#    Replacements must be POS-compatible drop-ins.
# ---------------------------------------------------------------------------
AI_WORDS: dict[str, list[str]] = {
    # verbs
    "delve": ["look", "dig", "get"],
    "leverage": ["use", "tap", "draw on", "exploit"],
    "leveraging": ["using", "tapping", "drawing on"],
    "leverages": ["uses", "taps", "draws on"],
    "utilize": ["use"],
    "utilizes": ["uses"],
    "utilizing": ["using"],
    "utilization": ["use"],
    "foster": ["build", "encourage", "grow", "help"],
    "fosters": ["builds", "encourages", "grows"],
    "fostering": ["building", "encouraging", "growing"],
    "facilitate": ["ease", "help", "enable", "simplify"],
    "facilitates": ["eases", "helps", "enables"],
    "harness": ["use", "tap", "exploit"],
    "harnessing": ["using", "tapping"],
    "empower": ["enable", "equip", "help"],
    "empowers": ["enables", "equips", "helps"],
    "empowering": ["enabling", "equipping"],
    "streamline": ["simplify", "tighten", "speed up", "clean up"],
    "streamlines": ["simplifies", "tightens", "speeds up"],
    "streamlining": ["simplifying", "tightening"],
    "underscore": ["show", "stress", "point up"],
    "underscores": ["shows", "stresses", "makes clear"],
    "underscoring": ["showing", "stressing"],
    "showcase": ["show", "display", "present"],
    "showcases": ["shows", "displays", "presents"],
    "showcasing": ["showing", "displaying"],
    "encompass": ["cover", "include", "span"],
    "encompasses": ["covers", "includes", "spans"],
    "encompassing": ["covering", "including"],
    "embody": ["capture", "reflect", "stand for"],
    "embodies": ["captures", "reflects", "stands for"],
    "elevate": ["raise", "lift", "improve"],
    "elevates": ["raises", "lifts", "improves"],
    "cultivate": ["build", "grow", "develop"],
    "cultivates": ["builds", "grows", "develops"],
    "navigate": ["handle", "work through", "get through"],
    "navigating": ["handling", "working through"],
    "spearhead": ["lead", "head", "drive"],
    "revolutionize": ["change", "overhaul", "upend"],
    "revolutionizes": ["changes", "overhauls"],
    "revolutionizing": ["changing", "overhauling"],
    "optimize": ["improve", "tune", "sharpen"],
    "optimizes": ["improves", "tunes"],
    "enhance": ["improve", "boost", "sharpen", "strengthen"],
    "enhances": ["improves", "boosts", "strengthens"],
    "enhancing": ["improving", "boosting"],
    "enhanced": ["improved", "strengthened"],
    "ensure": ["guarantee", "secure"],
    "ensures": ["guarantees", "secures"],
    "ensuring": ["guaranteeing"],
    "demonstrate": ["show", "indicate"],
    "demonstrates": ["shows", "indicates"],
    "exemplify": ["illustrate", "show"],
    "exemplifies": ["illustrates", "shows"],
    "align": ["match", "fit", "line up"],
    "aligns": ["matches", "fits", "lines up"],
    "aligned": ["matched", "in step", "lined up"],
    "mitigate": ["reduce", "soften", "limit", "blunt"],
    "mitigates": ["reduces", "limits"],
    "amplify": ["boost", "magnify", "widen"],
    "amplifies": ["boosts", "magnifies"],
    "prioritize": ["put first", "focus on", "rank"],
    "prioritizes": ["puts first", "focuses on"],
    # adjectives
    "crucial": ["important", "key", "critical", "central"],
    "pivotal": ["key", "central", "decisive"],
    "vital": ["essential", "necessary", "central"],
    "paramount": ["critical", "decisive"],
    "comprehensive": ["thorough", "full", "complete", "detailed"],
    "robust": ["strong", "solid", "sturdy", "reliable"],
    "seamless": ["smooth", "trouble-free", "frictionless"],
    "seamlessly": ["smoothly", "cleanly", "without friction"],
    "intricate": ["complicated", "detailed", "fiddly"],
    "nuanced": ["subtle", "layered", "fine-grained"],
    "multifaceted": ["many-sided", "complex", "layered"],
    "holistic": ["whole", "overall", "rounded"],
    "innovative": ["new", "inventive", "fresh", "original"],
    "cutting-edge": ["new", "advanced", "latest"],
    "state-of-the-art": ["latest", "top", "best available"],
    "groundbreaking": ["new", "first", "original"],
    "transformative": ["far-reaching", "big", "sweeping"],
    "unprecedented": ["record", "unmatched"],
    "profound": ["deep", "big", "serious"],
    "remarkable": ["striking", "notable", "impressive"],
    "invaluable": ["priceless", "irreplaceable"],
    "indispensable": ["essential", "necessary"],
    "meticulous": ["careful", "painstaking", "thorough"],
    "meticulously": ["carefully", "painstakingly"],
    "diverse": ["varied", "mixed", "different"],
    "vibrant": ["lively", "busy", "colourful"],
    "dynamic": ["shifting", "lively", "fast-moving"],
    "myriad": ["many", "countless"],
    "plethora": ["glut", "pile", "abundance"],
    "significant": ["large", "big", "notable", "real"],
    "substantial": ["large", "sizeable", "big"],
    "notable": ["worth noting", "striking"],
    "compelling": ["strong", "persuasive", "hard to argue with"],
    "essential": ["necessary", "needed", "basic"],
    "efficient": ["lean", "economical", "quick"],
    "effective": ["useful", "successful", "solid"],
    "versatile": ["flexible", "adaptable", "handy"],
    "sophisticated": ["advanced", "refined", "complex"],
    "unparalleled": ["unmatched", "unbeaten"],
    "ever-evolving": ["shifting", "always changing"],
    "rapidly evolving": ["fast-changing", "shifting quickly"],
    # nouns
    "realm": ["area", "field", "space", "world"],
    "landscape": ["scene", "field", "picture", "terrain"],
    "tapestry": ["mix", "blend", "weave"],
    "testament": ["proof", "sign", "evidence"],
    "cornerstone": ["foundation", "base", "backbone"],
    "backbone": ["core", "foundation", "spine"],
    "paradigm": ["model", "pattern", "approach"],
    "synergy": ["overlap", "fit", "combined effect"],
    "ecosystem": ["network", "environment", "setup"],
    "framework": ["structure", "system", "setup", "scaffolding"],
    "blueprint": ["plan", "outline", "design"],
    "roadmap": ["plan", "schedule", "outline"],
    "journey": ["process", "path", "run", "road"],
    "endeavor": ["effort", "attempt", "project"],
    "endeavour": ["effort", "attempt", "project"],
    "insights": ["findings", "takeaways", "lessons"],
    "insight": ["finding", "takeaway", "read"],
    "nuance": ["subtlety", "detail", "shade"],
    "aspect": ["part", "side", "element"],
    "facet": ["side", "part", "angle"],
    "arena": ["field", "area", "space"],
    "sphere": ["field", "area"],
    "domain": ["field", "area"],
    "hub": ["centre", "focal point"],
    "powerhouse": ["heavyweight", "leader"],
    "catalyst": ["trigger", "spark", "driver"],
    "beacon": ["signal", "example", "landmark"],
    "treasure trove": ["goldmine", "rich source", "stash"],
    "game-changer": ["turning point", "big shift"],
    "deep dive": ["close look", "detailed look"],
    "solutions": ["tools", "options", "fixes"],
    "capabilities": ["abilities", "features", "strengths"],
    "functionalities": ["features", "functions"],
    "methodology": ["method", "approach", "way"],
    "implementation": ["rollout", "setup", "adoption"],
    "utilization": ["use", "usage"],
    "individuals": ["people", "folks"],
    "stakeholders": ["parties", "those involved"],
    "practitioners": ["professionals", "specialists"],
    "considerations": ["factors", "issues", "points"],
    "implications": ["consequences", "effects"],
}

# ---------------------------------------------------------------------------
# 3. Sentence-initial connectives.  LLMs open ~30% of sentences with one of
#    these; humans sit nearer 8%.  ``""`` (drop it) is deliberately first.
# ---------------------------------------------------------------------------
OPENERS: dict[str, list[str]] = {
    "moreover": ["", "and", "on top of that", "also"],
    "furthermore": ["", "and", "besides that", "there's more:"],
    "additionally": ["", "also", "on top of that", "and"],
    "in addition": ["", "also", "on top of that"],
    "consequently": ["", "so", "which means", "as a result"],
    "therefore": ["", "so", "which is why"],
    "thus": ["", "so", "which means"],
    "hence": ["", "so", "which is why"],
    "accordingly": ["", "so", "so then"],
    "subsequently": ["", "then", "after that", "later"],
    "nevertheless": ["still", "even so", "but", "all the same"],
    "nonetheless": ["still", "even so", "all the same"],
    "however": ["but", "though", "still", "that said"],
    "conversely": ["the other way round", "flip that", "on the other side"],
    "notably": ["", "in particular", "worth flagging:"],
    "importantly": ["", "and this matters:", "here's the thing:"],
    "ultimately": ["", "in the end", "finally"],
    "essentially": ["", "basically", "more or less"],
    "fundamentally": ["", "at bottom", "basically"],
    "indeed": ["", "in fact", "actually"],
    "overall": ["", "on balance", "taken together"],
    "specifically": ["", "in particular", "namely"],
    "particularly": ["", "especially"],
    "similarly": ["", "likewise", "same story"],
    "in contrast": ["but", "the opposite happens", "flip that"],
    "on the other hand": ["but", "then again", "flip side"],
    "for instance": ["for example", "say", "take"],
    "for example": ["for instance", "say", "take"],
    "in fact": ["", "actually", "really"],
    "as a result": ["so", "which meant", "the upshot:"],
    "in essence": ["", "basically", "put simply"],
    "to that end": ["", "so", "with that in mind"],
    "in light of": ["given", "because of"],
    "given that": ["since", "because"],
    "that said": ["still", "but", "even so"],
}

# Connectives that are grammatically mid-sentence; used to vary rhythm.
MID_CONNECTIVES: dict[str, list[str]] = {
    "in order to": ["to"],
    "as well as": ["and", "plus"],
    "such as": ["like", "for example"],
    "including": ["like", "such as"],
    "prior to": ["before"],
    "subsequent to": ["after"],
    "in the event that": ["if"],
    "for the purpose of": ["to", "for"],
    "with the exception of": ["except", "apart from"],
    "on account of": ["because of"],
    "in spite of": ["despite"],
    "by means of": ["through", "with", "using"],
    "a number of": ["several", "some", "a few"],
    "the majority of": ["most"],
    "a small number of": ["a few"],
    "at this point in time": ["now"],
    "in the near future": ["soon"],
    "on a regular basis": ["regularly", "often"],
    "in many cases": ["often"],
    "in some cases": ["sometimes"],
    "it is possible that": ["maybe", "possibly"],
}

# ---------------------------------------------------------------------------
# 4. Contractions.  Humans contract; formal LLM output usually does not.
#    Applied probabilistically and only in permissive registers.
# ---------------------------------------------------------------------------
CONTRACTIONS: dict[str, str] = {
    "it is": "it's", "it has": "it's", "that is": "that's", "there is": "there's",
    "there has": "there's", "here is": "here's", "what is": "what's",
    "who is": "who's", "he is": "he's", "she is": "she's",
    "they are": "they're", "we are": "we're", "you are": "you're",
    "i am": "I'm", "we have": "we've", "they have": "they've",
    "you have": "you've", "i have": "I've", "we will": "we'll",
    "they will": "they'll", "you will": "you'll", "i will": "I'll",
    "it will": "it'll", "that will": "that'll", "we would": "we'd",
    "they would": "they'd", "you would": "you'd", "i would": "I'd",
    "do not": "don't", "does not": "doesn't", "did not": "didn't",
    "is not": "isn't", "are not": "aren't", "was not": "wasn't",
    "were not": "weren't", "have not": "haven't", "has not": "hasn't",
    "had not": "hadn't", "will not": "won't", "would not": "wouldn't",
    "could not": "couldn't", "should not": "shouldn't", "cannot": "can't",
    "can not": "can't", "must not": "mustn't", "let us": "let's",
}

# The reverse map is used to *expand* contractions when the target register is
# academic - variety in both directions is what raises burstiness.
#
# It CANNOT be derived by inverting CONTRACTIONS: several keys share a value
# ("it is" and "it has" both give "it's"), so the inversion kept whichever came
# last and expansion produced "There has also an expectations component" after
# an earlier pass had contracted "there is" to "there's".  The expansion of an
# ambiguous contraction is written out explicitly, always choosing the "is"
# reading, which is right far more often.
EXPANSIONS: dict[str, str] = {
    "it's": "it is", "that's": "that is", "there's": "there is",
    "here's": "here is", "what's": "what is", "who's": "who is",
    "he's": "he is", "she's": "she is",
    "they're": "they are", "we're": "we are", "you're": "you are",
    "i'm": "I am", "we've": "we have", "they've": "they have",
    "you've": "you have", "i've": "I have", "we'll": "we will",
    "they'll": "they will", "you'll": "you will", "i'll": "I will",
    "it'll": "it will", "that'll": "that will", "we'd": "we would",
    "they'd": "they would", "you'd": "you would", "i'd": "I would",
    "don't": "do not", "doesn't": "does not", "didn't": "did not",
    "isn't": "is not", "aren't": "are not", "wasn't": "was not",
    "weren't": "were not", "haven't": "have not", "hasn't": "has not",
    "hadn't": "had not", "won't": "will not", "wouldn't": "would not",
    "couldn't": "could not", "shouldn't": "should not", "can't": "cannot",
    "mustn't": "must not", "let's": "let us",
}

# ---------------------------------------------------------------------------
# 5. Human "noise": hedges, asides and discourse particles.  Injected sparsely
#    (register-gated) because they are the strongest human signal there is.
# ---------------------------------------------------------------------------
HEDGES = [
    "roughly", "more or less", "pretty much", "by and large", "for the most part",
    "as far as it goes", "give or take", "at least in practice", "so to speak",
    "in most cases", "usually", "often enough", "not always, but usually",
]

DOWNTONERS = ["fairly", "somewhat", "reasonably", "a bit", "rather", "quite"]

BOOSTERS = ["clearly", "plainly", "no question", "certainly", "definitely"]

ASIDES = [
    "which is the interesting part",
    "and that matters",
    "though not always",
    "at least on paper",
    "for better or worse",
    "in practice anyway",
    "which surprises people",
]

# Openers a human uses that an LLM rarely does.
# Colon-terminated openers were removed: a later pass could move the phrase
# that followed them, stranding "Worth noting." as a fragment.
HUMAN_OPENERS = [
    "Still,", "Even so,", "Then again,", "Granted,", "True,", "Fair enough,",
    "That aside,", "Either way,", "Odd as it sounds,", "Put simply,",
    "Admittedly,", "In fairness,", "Curiously,",
]

# ---------------------------------------------------------------------------
# 6. Structural cliches - whole-sentence templates LLMs reuse.
# ---------------------------------------------------------------------------
CLICHE_TEMPLATES = [
    r"^it(?:'s| is) not (?:just|only) about [^,.]+, (?:it(?:'s| is)|but) about",
    r"^(?:this|that) is where [^.]+ comes? (?:in|into play)\.?$",
    r"^but (?:here(?:'s| is) the thing|that(?:'s| is) not all)",
    r"^the (?:truth|reality) is,? ",
    r"^think of (?:it|this) (?:as|like) ",
    r"^imagine (?:a|an|the|you)",
    r"^picture (?:this|a|an) ",
    r"^so,? what does (?:this|that) mean\??",
    r"^why does (?:this|that) matter\??",
    r"^and (?:that|this) (?:is|'s) exactly why",
]

# Words that must never be replaced regardless of what else matches.
NEVER_REPLACE = {
    "not", "no", "never", "none", "nothing", "neither", "nor", "without",
    "must", "shall", "may", "cannot", "should", "if", "unless", "except",
    "all", "every", "each", "any", "some", "most", "least", "more", "less",
    "increase", "decrease", "rise", "fall", "above", "below", "before",
    "after", "always", "only", "and", "or", "but",
}

# Register detection: presence of these argues for a formal document where
# contractions / slang injection must stay off.
FORMAL_MARKERS = {
    "hereby", "herein", "thereof", "pursuant", "aforementioned", "whereas",
    "notwithstanding", "shall", "hypothesis", "methodology", "abstract",
    "et al", "p <", "confidence interval", "statistically significant",
    "the authors", "this study", "this paper", "we conclude", "respondents",
    "clause", "article", "regulation", "directive", "plaintiff", "defendant",
}

INFORMAL_MARKERS = {
    "you", "your", "i ", "we ", "let's", "don't", "really", "pretty", "stuff",
    "thing", "okay", "ok", "yeah", "gonna", "kind of", "sort of",
}

# ---------------------------------------------------------------------------
# 7. Typography habits.  LLMs use typographically "correct" characters; people
#    typing in Word/Notepad mostly do not.
# ---------------------------------------------------------------------------
TYPOGRAPHY: dict[str, str] = {
    # The single loudest AI tell: LLMs love the em dash, Word typists do not.
    "—": ", ",          # em dash
    "–": "-",           # en dash
    "−": "-",           # minus sign
    # Smart quotes -> straight quotes
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"',
    "′": "'", "″": '"',
    # Ellipsis
    "…": "...",
    # Exotic spaces -> plain space
    " ": " ", " ": " ", " ": " ", " ": " ",
    " ": " ", " ": " ", " ": " ", "　": " ",
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",
    # Invisible characters: strip outright.  They are a watermarking vector and
    # several detectors flag their mere presence.
    "­": "", "​": "", "‌": "", "‍": "", "⁠": "",
    "﻿": "", "᠎": "", "؜": "",
    "‎": "", "‏": "", "‪": "", "‫": "", "‬": "",
    "‭": "", "‮": "", "⁦": "", "⁧": "", "⁨": "",
    "⁩": "",
    # Ligatures LLM/PDF text sometimes carries
    "ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff",
    "ﬃ": "ffi", "ﬄ": "ffl",
    # Bullets that leak into prose
    "•": "-", "●": "-", "▪": "-", "‣": "-",
    "⁃": "-", "·": "-",
}

SENTENCE_ENDERS = ".!?"
