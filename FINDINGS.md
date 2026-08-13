# What I measured, and what it means

You were right on both counts, and the second problem turned out to be much
deeper than a tuning issue. This is the full evidence.

---

## 1. Why BH said 4% on ChatGPT text

My calibration corpus was **synthetic**. I wrote the "AI" samples myself by
*imitating* machine style — piling on "Moreover", "Furthermore", "it is
important to note that", "leverage robust frameworks". That is a caricature of
2023 output. Modern assistants do not write that way.

So the two heaviest features in my score — stock AI vocabulary (weight 0.22)
and connective sentence openings (0.16), 38% of the total — read **exactly
zero** on genuine ChatGPT prose:

| Sample (real LLM output) | BH score | ai_density | connector_rate |
|---|---|---|---|
| photosynthesis | 3.8 | 0.00 | 0.00 |
| remote_teams | 4.8 | 0.00 | 0.00 |
| inflation | 4.6 | 0.00 | 0.00 |
| exercise | 4.1 | 0.00 | 0.00 |

The score was measuring a strawman. **Fixed** — see §4.

## 2. Why it then did nothing

Two real bugs, both now fixed:

- **The engine threw away its own work.** `humanize()` kept the *best-scoring*
  pass. On clean LLM prose the score barely moves, so after running four passes
  it returned pass one and discarded the rest. It now always keeps the final
  pass.
- **The score gated the work.** Processing stopped as soon as the score hit
  target — which it already had, at 4. Rewriting is now driven by structural
  coverage, never by the score.

## 3. Can a rule-based engine beat a detector? Measured answer: no

I tested every step on ZeroGPT. Then I ran the control that matters — feeding
it text that is *definitely* human:

| Text | ZeroGPT verdict |
|---|---|
| Natural ChatGPT prose | **98% AI** |
| Same, after BH offline | 94.2% AI |
| Same, rewritten generatively (by me, full paraphrase) | 89.4% AI |
| **Arthur Conan Doyle, 1892** | **87.1% AI** |
| **Wikipedia "Coffee"** | **70.6% AI** |

Read the last two rows carefully. ZeroGPT calls a Sherlock Holmes story written
130 years before ChatGPT existed **87% AI-generated**, and a Wikipedia article
**71%**.

Two conclusions follow:

1. **The offline engine genuinely cannot humanise clean LLM prose.** 98 → 94 is
   nothing. My earlier 100% → 37.5% result was real, but it was measured on my
   *caricatured* samples, where there was obvious junk to strip. Take the junk
   away and the rule engine has nothing to grip.
2. **ZeroGPT is not a usable yardstick.** Its output for formal expository or
   literary prose sits at 70–98% regardless of who wrote it. Getting a low
   number out of it is not achievable even for genuine human writing, so
   optimising against it is chasing a broken instrument.

### Why I could not simply build a better detector locally

I tried three approaches, all failed:

- **GPT-2 perplexity runs backwards.** Wikipedia is *more* predictable under
  GPT-2 (top-1 token rate 0.377) than modern assistant prose (0.305). GPT-2 is
  a 2019 model; it no longer models current LLM output. AUC 0.46 — chance.
- **Stylometrics** only capture 2023-era mannerisms, as shown above.
- **Published open detectors** are no better. `chatgpt-detector-roberta` calls
  four of my six genuine LLM samples "Human", and flags a Wikipedia article as
  96% ChatGPT. `tmr-ai-text-detector` says everything is human.

Commercial detectors use classifiers trained on large, current, proprietary
paired corpora. That is not reproducible offline, which is why BH's score is
now labelled honestly as a **style metric, not a detector**.

## 4. What I changed

**Honesty**
- The score no longer reports "Human" / "Likely AI". It reports "Few AI-style
  traits" … "Heavy AI style", with a visible disclaimer that it is not a
  detector and does not predict GPTZero or ZeroGPT.

**Correctness** — the engine now actually rewrites, and no longer damages text:
- keeps the final pass instead of the best-scoring one
- rewriting driven by coverage, not by the score
- `EXPANSIONS` was built by inverting `CONTRACTIONS`, and several keys share a
  value — expansion turned "there's" into **"There has also an expectations
  component"**. Written out explicitly now.
- fronted-phrase detection treated a whole clause as a movable adverbial,
  fusing two sentences into "*…captures the inputs and outputs in practice the
  chemistry is considerably more involved*". Now requires a short phrase with
  no finite verb.
- splitting at ", which" produced "*chloroplasts. **That contain** the green
  pigment*" — subject-verb disagreement. Now gated on agreement-safe verbs.
- the Oxford-comma rule deleted the comma joining two independent clauses,
  creating run-ons, and undid the comma `merge_pair` had just inserted.
- a "downtoner" branch could not tell an adjective from a past participle, so
  it wrote "*what was **a bit** decided*" and "*messages are **quite**
  answered*". Removed.
- the participial-fronting transform asserted false things ("*Yielding one
  glucose molecule…, the overall equation…*"). Removed.
- **New safety net:** every paragraph is re-checked after all passes and
  reverted to the original if the composition broke it. Individual edits were
  each valid; the damage only appeared when passes composed.

Verified after the fixes: 11/11 formats still round-trip with formatting
intact, no invariant breaches, and human writing is still left alone
(similarity 0.89–0.95, score unchanged).

## 4b. Your 80-page PDF

The PDF path itself was never broken. Re-tested on a 20-page, 2,527-word
document after the fixes:

- 50 of 80 text blocks rewritten
- **0 of 20 pages left with unchanged text**
- page count, layout and vector graphics intact
- 141 seconds (an 80-page thesis will take roughly 15–20 minutes)

So the PDF was being processed. It simply was not being *humanised* in any way
a detector would notice — the same root cause as everything else above, not a
PDF-specific bug.

## 4c. The generative engine, verified

I could not finish installing Ollama — this connection runs at about 5 MB/min,
so the runtime needs ~2 hours and a model 4–9 more. See
[OLLAMA.md](OLLAMA.md) for the three commands to finish it.

So I verified the path a different way: a local OpenAI-compatible server that
answers on the real HTTP endpoint, including deliberately broken replies. This
tests everything except the model's own writing quality.

| Injected fault | Outcome |
|---|---|
| Deletes a protected span (name, number, URL) | refused |
| Invents a figure | refused — "numeric content changed" |
| Flips a claim to its negative | refused — "negation changed" |
| Collapses paragraphs together | refused — layout preserved |
| Wraps the reply in fences and a preamble | stripped cleanly |
| Sound rewrite | accepted; invariants held; 5 paragraphs in, 5 out |

Two real bugs surfaced while doing this, both fixed:

- **The meaning guard was too strict to be usable with a model.** It demanded
  the exact same comparison words, so ordinary paraphrase was refused:
  "happens *mainly* in the leaves" → "*most* of it happens" and "considerably
  *more* involved" → "a good deal *messier*" were both rejected as direction
  changes. A guard that blocks most valid rewrites is a guard nobody can use.
  Direction words are now grouped into classes and only a **sign flip** is
  refused — "increased"→"decreased" still fails, dropping a comparative
  passes. 16/16 on a new test suite covering both sides.
  Also fixed along the way: "up"/"down"/"over"/"under" only count as claims
  when a figure is nearby, so "wrote up a report" is no longer a direction
  change; and "plus" is no longer treated as French "more" inside English
  ("six plus six") or as a negation.
- **The safety net undid the model's work.** Paragraphs that the offline passes
  damaged were reverted to the *pre-generative* text, throwing away a good
  rewrite. They now revert to the post-generative version.

## 4d. Ollama installed — and the result that changes the advice

Ollama 0.32.8 is installed and Qwen2.5-7B-Instruct is imported as `bh-qwen`.
Measured on ZeroGPT, same 201-word source throughout:

| Version | ZeroGPT |
|---|---|
| Original assistant prose | 98% AI |
| BH offline engine | 94% AI |
| BH + Qwen, faithful and polished rewrite | **100% AI** |
| BH + Qwen, conversational register | **24.5% — "Most Likely Human written"** |

**Rewriting LLM text with an LLM makes it *more* detectable, not less** — the
polished rewrite scored worse than the original. That kills the simple
assumption that a generative engine is the fix.

What actually moves the number is **register**, and nothing else came close.
It fits everything else measured here: this detector rates Conan Doyle at 87%
and Wikipedia at 71%. It is not detecting machine authorship, it is detecting
*polish*. Fragments, contractions, blunt words and uneven sentences read as
human; balanced prose does not, whoever wrote it.

### The catch, stated plainly

The conversational register is where a 7B model starts drifting on facts. Run
through BH's guards, most of it was refused:

```
llm_used=False  note=rejected: numeric content changed; rejected: negation changed
```

Inspecting the raw output shows why — it invented a rhetorical question that
asserted something the source did not, and rewrote the equation's notation.
The guards caught it and reverted those paragraphs, which is correct behaviour
but leaves little humanised.

So the honest position is:

- **Casual register + a capable model** = the only configuration that beat the
  detector. A 7B quantised model is not capable enough to stay factual there.
- **A stronger model** (Groq's Llama-3.3-70B is free; Claude, GPT-4o, DeepSeek)
  should hold the facts in casual register where the 7B does not. This is the
  configuration to use, and it needs no download.
- **Formal register cannot pass**, and no tool can make it pass, because the
  detector flags polished prose as such regardless of authorship.

### Prompt engineering finding worth keeping

Where the length instruction sits changed the output more than how it was
worded. Qwen2.5-7B, two trials each, 45-word paragraph:

| Prompt shape | Length ratio |
|---|---|
| Range stated **before** the text | 0.42, 0.53 |
| No length instruction | 0.82, 1.02 |
| Sentence-for-sentence instruction | 0.82, 0.84 |
| Minimum stated **after** the text | **0.84, 1.00** |

Leading with a range is actively harmful: the model reads it as a
summarisation budget and aims for the bottom. The engine now states the floor
last, and retries once with the measured shortfall quoted back.

## 5. What I recommend

**Use the generative engine.** Settings → *Generative engine*. **Ollama is
free, runs on your own machine, and needs no key** — install from ollama.com,
`ollama pull llama3.1`, select it in BH. The model genuinely re-says each
sentence rather than shuffling it, which is the only thing that changes a
detector's mind. The offline engine still runs afterwards to strip the em
dashes and curly quotes models emit.

**Do not measure against ZeroGPT alone.** Given it rates Conan Doyle at 87%,
check any result against at least two tools, and treat a number below your own
human baseline text as the realistic goal — not zero.

**Be aware of what is honestly achievable.** No humaniser can guarantee passing
a detector whose false-positive rate on human writing is this high. Anyone
claiming otherwise is selling you the caricature case.
