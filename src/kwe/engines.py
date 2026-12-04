"""Implementations of the 5 KWE engines:
1. RAKE (rake-nltk with Vietnamese + English stopwords)
2. YAKE (statistical, language-independent, with pure-Python jellyfish fallback for Windows App Control)
3. TextRank (Unicode-safe graph PageRank over word co-occurrence)
4. KeyBERT (multilingual Sentence-BERT embeddings on GPU/CPU)
5. Transformer NER (Vietnamese/Multilingual Electra NER on PyTorch GPU/CPU)
(+ optional underthesea_ner & spacy_ner for extra comparison)
"""

from __future__ import annotations

import re
import sys
import types

from src.kwe.base import BaseKWE
from src.schemas import KeywordItem
from src.stopwords_vi import ALL_STOPWORDS, normalize_whitespace

_WORD_RE = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*|\d+", re.UNICODE)


def _ensure_jellyfish_available() -> None:
    """Provide a pure-Python jellyfish shim if Windows Smart App Control blocks _rustyfish.pyd."""
    if "jellyfish" in sys.modules:
        return
    try:
        import jellyfish  # noqa: F401
        return
    except (ImportError, OSError):
        pass

    def _levenshtein_distance(s1: str, s2: str) -> int:
        if s1 == s2:
            return 0
        if len(s1) < len(s2):
            s1, s2 = s2, s1
        if not s2:
            return len(s1)
        prev = list(range(len(s2) + 1))
        for i, c1 in enumerate(s1, start=1):
            curr = [i]
            for j, c2 in enumerate(s2, start=1):
                cost = 0 if c1 == c2 else 1
                curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
            prev = curr
        return prev[-1]

    def _jaro_similarity(s1: str, s2: str) -> float:
        if s1 == s2:
            return 1.0
        len1, len2 = len(s1), len(s2)
        if len1 == 0 or len2 == 0:
            return 0.0
        match_dist = max(len1, len2) // 2 - 1
        s1_matches = [False] * len1
        s2_matches = [False] * len2
        matches = 0
        for i in range(len1):
            start = max(0, i - match_dist)
            end = min(i + match_dist + 1, len2)
            for j in range(start, end):
                if s2_matches[j] or s1[i] != s2[j]:
                    continue
                s1_matches[i] = True
                s2_matches[j] = True
                matches += 1
                break
        if matches == 0:
            return 0.0
        t = 0
        k = 0
        for i in range(len1):
            if not s1_matches[i]:
                continue
            while not s2_matches[k]:
                k += 1
            if s1[i] != s2[k]:
                t += 1
            k += 1
        transpositions = t / 2.0
        return (matches / len1 + matches / len2 + (matches - transpositions) / matches) / 3.0

    shim = types.ModuleType("jellyfish")
    shim.levenshtein_distance = _levenshtein_distance
    shim.jaro_similarity = _jaro_similarity
    shim.jaro_winkler_similarity = _jaro_similarity
    sys.modules["jellyfish"] = shim


class RakeKWE(BaseKWE):
    name = "rake"
    label = "RAKE (rake-nltk + VI/EN stopwords)"
    category = "Thống kê"

    def _extract_impl(self, text: str, top_k: int = 5) -> list[KeywordItem]:
        from rake_nltk import Rake

        rake = Rake(
            stopwords=ALL_STOPWORDS,
            punctuations=set(".,;:!?()[]{}\"'/\\|—–-~*•·"),
            min_length=1,
            max_length=5,
            include_repeated_phrases=False,
        )
        sentences = [s.strip() for s in re.split(r"[\n.!?;|•·]+", text) if s.strip()]
        if not sentences:
            sentences = [text]
        rake.extract_keywords_from_sentences(sentences)
        ranked = rake.get_ranked_phrases_with_scores()

        items: list[KeywordItem] = []
        seen: set[str] = set()
        for score, phrase in ranked:
            p = normalize_whitespace(phrase)
            if not p or p.lower() in seen:
                continue
            seen.add(p.lower())
            items.append(KeywordItem(phrase=p, score=round(float(score), 4), source=self.name))
            if len(items) >= top_k:
                break
        return items


class YakeKWE(BaseKWE):
    name = "yake"
    label = "YAKE"
    category = "Thống kê"

    def _extract_impl(self, text: str, top_k: int = 5) -> list[KeywordItem]:
        _ensure_jellyfish_available()
        import yake

        extractor = yake.KeywordExtractor(
            lan="vi",
            n=3,
            dedupLim=0.75,
            dedupFunc="seqm",
            windowsSize=1,
            top=top_k * 2,
            stopwords=ALL_STOPWORDS,
        )
        raw = extractor.extract_keywords(text)
        items: list[KeywordItem] = []
        seen: set[str] = set()
        for phrase, raw_score in raw:
            p = normalize_whitespace(phrase)
            if not p or p.lower() in seen:
                continue
            seen.add(p.lower())
            inv_score = 1.0 / (1.0 + max(float(raw_score), 0.0))
            items.append(KeywordItem(phrase=p, score=round(inv_score, 4), source=self.name))
            if len(items) >= top_k:
                break
        return items


class TextRankKWE(BaseKWE):
    name = "textrank"
    label = "TextRank (Graph PageRank)"
    category = "Đồ thị"

    def _extract_impl(self, text: str, top_k: int = 5) -> list[KeywordItem]:
        import networkx as nx

        tokens = _WORD_RE.findall(text)
        if not tokens:
            return []

        filtered = [t for t in tokens if t.lower() not in ALL_STOPWORDS and len(t) > 1]
        if not filtered:
            filtered = tokens

        graph = nx.Graph()
        window = 3
        for idx, tok in enumerate(filtered):
            u = tok.lower()
            graph.add_node(u)
            for j in range(idx + 1, min(idx + window + 1, len(filtered))):
                v = filtered[j].lower()
                if u != v:
                    weight = graph[u][v]["weight"] + 1.0 if graph.has_edge(u, v) else 1.0
                    graph.add_edge(u, v, weight=weight)

        if graph.number_of_nodes() == 0:
            return []

        if graph.number_of_edges() == 0:
            scores = {n: 1.0 / graph.number_of_nodes() for n in graph.nodes()}
        else:
            scores = nx.pagerank(graph, weight="weight")

        phrase_scores: dict[str, tuple[str, float]] = {}
        n_tok = len(tokens)
        for i in range(n_tok):
            for length in range(1, min(5, n_tok - i + 1)):
                span = tokens[i : i + length]
                if span[0].lower() in ALL_STOPWORDS or span[-1].lower() in ALL_STOPWORDS:
                    continue
                content_scores = [scores[w.lower()] for w in span if w.lower() in scores]
                if not content_scores:
                    continue
                phrase_score = sum(content_scores) * (1.0 + 0.12 * (len(content_scores) - 1))
                phrase_str = " ".join(span)
                key = phrase_str.lower()
                if key not in phrase_scores or phrase_score > phrase_scores[key][1]:
                    phrase_scores[key] = (phrase_str, phrase_score)

        ranked = sorted(phrase_scores.values(), key=lambda x: x[1], reverse=True)

        items: list[KeywordItem] = []
        chosen_low: list[str] = []
        for phrase, score in ranked:
            p_low = phrase.lower()
            if any(p_low in prev or prev in p_low for prev in chosen_low):
                continue
            chosen_low.append(p_low)
            items.append(KeywordItem(phrase=phrase, score=round(float(score), 4), source=self.name))
            if len(items) >= top_k:
                break
        return items


class KeyBertKWE(BaseKWE):
    name = "keybert"
    label = "KeyBERT (Multilingual SBERT)"
    category = "Học sâu"

    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2") -> None:
        self.model_name = model_name
        self._model = None

    def _get_model(self):
        if self._model is None:
            import torch
            from keybert import KeyBERT
            from sentence_transformers import SentenceTransformer

            device = "cuda" if torch.cuda.is_available() else "cpu"
            st_model = SentenceTransformer(self.model_name, device=device)
            self._model = KeyBERT(model=st_model)
        return self._model

    def _extract_impl(self, text: str, top_k: int = 5) -> list[KeywordItem]:
        kw_model = self._get_model()
        word_count = len(text.split())
        if word_count <= 3:
            return [KeywordItem(phrase=text, score=1.0, source=self.name)]

        max_ngram = min(4, max(2, word_count))
        raw = kw_model.extract_keywords(
            text,
            keyphrase_ngram_range=(1, max_ngram),
            stop_words=list(ALL_STOPWORDS),
            use_mmr=True,
            diversity=0.55,
            top_n=top_k,
        )
        if not raw:
            raw = kw_model.extract_keywords(
                text,
                keyphrase_ngram_range=(1, max_ngram),
                stop_words=None,
                top_n=top_k,
            )
        return [
            KeywordItem(phrase=normalize_whitespace(p), score=round(float(s), 4), source=self.name)
            for p, s in raw
            if normalize_whitespace(p)
        ]


class TransformerNerKWE(BaseKWE):
    """Vietnamese + Multilingual Transformer NER running natively on PyTorch (GPU/CPU).

    Uses NlpHUST/ner-vietnamese-electra-base (trained on VLSP Vietnamese NER, recognizes both
    Vietnamese & foreign author names + titles/organizations) and combines entities with prominent
    title lines so book titles without named entities are still preserved.
    """

    name = "ner"
    label = "Vietnamese Transformer NER (Electra)"
    category = "Nhận diện thực thể (NER)"

    def __init__(self, model_name: str = "NlpHUST/ner-vietnamese-electra-base") -> None:
        self.model_name = model_name
        self._pipe = None

    def _get_pipe(self):
        if self._pipe is None:
            import torch
            from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline

            tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            model = AutoModelForTokenClassification.from_pretrained(self.model_name)
            device = 0 if torch.cuda.is_available() else -1
            self._pipe = pipeline(
                "ner",
                model=model,
                tokenizer=tokenizer,
                aggregation_strategy="simple",
                device=device,
            )
        return self._pipe

    def _extract_impl(self, text: str, top_k: int = 5) -> list[KeywordItem]:
        ner_pipe = self._get_pipe()
        # Preserve original lines; convert ALL-CAPS lines to Title Case for NER sensitivity
        lines = [normalize_whitespace(ln) for ln in text.splitlines() if normalize_whitespace(ln)]
        ner_input = "\n".join(ln.title() if ln.isupper() and len(ln) > 4 else ln for ln in lines)

        raw_ents = ner_pipe(ner_input)
        type_weight = {"PERSON": 1.0, "PER": 1.0, "MISCELLANEOUS": 0.9, "MISC": 0.9, "ORGANIZATION": 0.75, "ORG": 0.75, "LOCATION": 0.65, "LOC": 0.65}

        scored: dict[str, KeywordItem] = {}
        for ent in raw_ents:
            phrase = normalize_whitespace(str(ent.get("word", "")).replace("##", ""))
            ent_group = str(ent.get("entity_group", "MISC")).upper()
            conf = float(ent.get("score", 0.5))
            if len(phrase) <= 1 or conf < 0.45:
                continue
            score = conf * type_weight.get(ent_group, 0.7)
            key = phrase.lower()
            if key not in scored or score > scored[key].score:
                scored[key] = KeywordItem(phrase=phrase, score=round(score, 4), source=f"ner:{ent_group}")

        # NER naturally catches author names well, but abstract book titles may have no PER/LOC tag.
        # Add concise non-entity cover lines as secondary candidates so full title+author is searchable.
        for ln in lines:
            key = ln.lower()
            if 2 <= len(ln.split()) <= 8 and not any(key in ex or ex in key for ex in scored):
                scored[key] = KeywordItem(phrase=ln, score=0.55, source="ner:line_candidate")

        ranked = sorted(scored.values(), key=lambda x: x.score, reverse=True)
        return ranked[:top_k]


class UndertheseaNerKWE(BaseKWE):
    """Optional Underthesea NER (may be blocked by Windows Smart App Control due to unsigned Rust .pyd)."""

    name = "underthesea_ner"
    label = "Underthesea NER (Tiếng Việt)"
    category = "Nhận diện thực thể (NER)"

    def _extract_impl(self, text: str, top_k: int = 5) -> list[KeywordItem]:
        from underthesea import ner

        tagged = ner(text)
        entities: list[tuple[str, str, float]] = []
        current_tokens: list[str] = []
        current_type: str = ""
        type_weight = {"PER": 1.0, "ORG": 0.75, "LOC": 0.65, "MISC": 0.8}

        def flush():
            nonlocal current_tokens, current_type
            if current_tokens:
                phrase = normalize_whitespace(" ".join(current_tokens))
                entities.append((phrase, current_type, type_weight.get(current_type, 0.7)))
                current_tokens = []
                current_type = ""

        for item in tagged:
            word = str(item[0])
            ner_tag = str(item[3]) if len(item) > 3 else "O"
            if ner_tag.startswith("B-"):
                flush()
                current_type = ner_tag[2:]
                current_tokens = [word]
            elif ner_tag.startswith("I-") and current_type == ner_tag[2:]:
                current_tokens.append(word)
            else:
                flush()
        flush()

        scored: dict[str, KeywordItem] = {}
        for phrase, ent_type, weight in entities:
            key = phrase.lower()
            if len(phrase) > 1 and (key not in scored or weight > scored[key].score):
                scored[key] = KeywordItem(phrase=phrase, score=round(weight, 4), source=f"ner:{ent_type}")

        return sorted(scored.values(), key=lambda x: x.score, reverse=True)[:top_k]


class SpacyNerKWE(BaseKWE):
    """Optional spaCy NER engine."""

    name = "spacy_ner"
    label = "spaCy NER (Multilingual)"
    category = "Nhận diện thực thể (NER)"

    def __init__(self) -> None:
        self._nlp = None

    def _get_nlp(self):
        if self._nlp is None:
            import spacy

            for model_name in ("xx_ent_wiki_sm", "en_core_web_sm"):
                try:
                    self._nlp = spacy.load(model_name)
                    break
                except OSError:
                    continue
            if self._nlp is None:
                raise RuntimeError("Chưa tải model spaCy. Chạy: python -m spacy download xx_ent_wiki_sm")
        return self._nlp

    def _extract_impl(self, text: str, top_k: int = 5) -> list[KeywordItem]:
        nlp = self._get_nlp()
        doc = nlp(text)
        weight_map = {"PER": 1.0, "PERSON": 1.0, "WORK_OF_ART": 1.0, "ORG": 0.75, "MISC": 0.7, "LOC": 0.6}
        scored: dict[str, KeywordItem] = {}
        for ent in doc.ents:
            p = normalize_whitespace(ent.text)
            if len(p) <= 1:
                continue
            w = weight_map.get(ent.label_, 0.6)
            key = p.lower()
            if key not in scored or w > scored[key].score:
                scored[key] = KeywordItem(phrase=p, score=w, source=f"spacy:{ent.label_}")
        return sorted(scored.values(), key=lambda x: x.score, reverse=True)[:top_k]


DEFAULT_KWE_ENGINES: list[str] = [
    "rake",
    "yake",
    "textrank",
    "keybert",
    "ner",
]

ALL_KWE_ENGINES: dict[str, type[BaseKWE]] = {
    "rake": RakeKWE,
    "yake": YakeKWE,
    "textrank": TextRankKWE,
    "keybert": KeyBertKWE,
    "ner": TransformerNerKWE,
    "underthesea_ner": UndertheseaNerKWE,
    "spacy_ner": SpacyNerKWE,
}

_KWE_INSTANCES: dict[str, BaseKWE] = {}


def get_kwe_engine(name: str) -> BaseKWE:
    key = name.lower().strip()
    if key not in ALL_KWE_ENGINES:
        raise ValueError(f"Unknown KWE engine '{name}'. Available: {list(ALL_KWE_ENGINES.keys())}")
    if key not in _KWE_INSTANCES:
        _KWE_INSTANCES[key] = ALL_KWE_ENGINES[key]()
    return _KWE_INSTANCES[key]
