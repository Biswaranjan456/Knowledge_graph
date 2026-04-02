import json
import os
import re
from collections import Counter
from pathlib import Path

import fitz
# from groq import Groq

def load_env_from_project_root():
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_from_project_root()

# GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
# GROQ_CLIENT = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

SKIP_TITLES = {
    "contents", "content", "table of contents", "index", "foreword", "preface",
    "appendix", "appendices", "glossary", "answers", "exercise", "exercises",
    "summary", "acknowledgements", "acknowledgment", "bibliography",
}

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can",
    "do", "does", "for", "from", "had", "has", "have", "how", "if", "in",
    "into", "is", "it", "its", "of", "on", "or", "our", "so", "that", "the",
    "their", "them", "there", "these", "they", "this", "to", "was", "were",
    "what", "when", "where", "which", "who", "why", "will", "with", "you",
    "your", "we", "he", "she", "i", "lesson", "chapter", "unit", "activity",
    "exercise", "summary", "introduction",
}

GENERIC_TOPIC_WORDS = {
    "covers", "cover", "introduces", "introduction", "discusses", "explores",
    "explore", "explains", "using", "understanding", "learn", "learning",
    "guide", "section", "chapter", "includes", "about", "through", "based",
    "concept", "concepts", "topic", "topics", "study", "focus", "focusing",
    "considers", "consider", "fundamental", "basic", "basics",
}

# ALLOWED_LLM_RELATIONS = {
#     "HAS_TOPIC",
#     "HAS_SUBTOPIC",
#     "HAS_KEYWORD",
#     "HAS_OPERATION",
#     "HAS_FORMULA",
#     "HAS_PROPERTY",
#     "HAS_TYPE",
#     "USES",
#     "REQUIRES",
#     "INCLUDES",
#     "EXAMPLE",
#     "PART_OF",
#     "PRODUCES",
#     "CONSISTS_OF",
# }

MATH_OPERATION_TERMS = {
    "addition", "subtraction", "multiplication", "division", "factorisation",
    "factorization", "simplification", "estimation", "rounding", "comparison",
    "counting", "measurement", "construction", "representation",
}

MATH_PROPERTY_TERMS = {
    "commutative property", "associative property", "distributive property",
    "place value", "equivalent fractions", "order of operations",
    "triangle inequality", "parallel lines", "intersecting lines",
    "decimal expansion", "number line",
}


# def call_llm(prompt):
#     if not GROQ_CLIENT:
#         raise RuntimeError("GROQ_API_KEY not configured")

#     response = GROQ_CLIENT.chat.completions.create(
#         model="llama-3.1-8b-instant",
#         messages=[{"role": "user", "content": prompt}],
#         max_tokens=2000,
#     )
#     return response.choices[0].message.content.strip()


def is_math_context(subject_name, chapter_title=""):
    text = f"{subject_name} {chapter_title}".lower()
    return "math" in text or "mathematics" in text or "ganita" in text


def extract_pdf_pages(pdf_path):
    doc = fitz.open(pdf_path)
    pages = []
    for i, page in enumerate(doc):
        pages.append({"page": i + 1, "text": page.get_text("text")})
    doc.close()
    return pages


def extract_pdf_text(pdf_path):
    pages = extract_pdf_pages(pdf_path)
    full_text = "\n".join(page["text"] for page in pages)
    return pages, full_text


def get_contents_text(pages):
    keywords = [
        r"\bCONTENTS\b", r"\bContents\b", r"\bTABLE OF CONTENTS\b",
        r"\bTable of Contents\b", r"\bCONTENT\b", r"\bIndex\b", r"\bINDEX\b",
    ]
    for i, p in enumerate(pages):
        for kw in keywords:
            if re.search(kw, p["text"]):
                return "\n".join(page["text"] for page in pages[i:min(i + 6, len(pages))])
    return "\n".join(p["text"] for p in pages[:15])


def clean_title(text):
    text = re.sub(r"\.{2,}\s*\d+\s*$", "", text)
    text = re.sub(r"\s+\d{1,3}\s*$", "", text)
    text = re.sub(r"\s+", " ", text).strip(" :-\t")
    return text


def is_valid_heading(text):
    lowered = clean_title(text).lower()
    if not lowered or lowered in SKIP_TITLES:
        return False
    if len(lowered) < 3:
        return False
    if re.fullmatch(r"[\d\W_]+", lowered):
        return False
    return True


def parse_contents_page(contents_text):
    chapters = []
    seen_numbers = set()
    lines = [line.strip() for line in contents_text.splitlines() if line.strip()]
    i = 0

    def extract_trailing_page(text):
        match = re.search(r"(\d{1,4})\s*$", text)
        return int(match.group(1)) if match else None

    def append_chapter(ch_num, ch_title, page_no=None):
        if (
            1 <= ch_num <= 50
            and ch_num not in seen_numbers
            and is_valid_heading(ch_title)
        ):
            chapters.append(
                {
                    "number": ch_num,
                    "title": f"Chapter {ch_num}: {clean_title(ch_title)}",
                    "page_no": page_no,
                    "topics": [],
                }
            )
            seen_numbers.add(ch_num)

    while i < len(lines):
        line = lines[i]

        spaced = re.match(r"^C\s+H\s+A\s+P\s+T\s+E\s+R\s+(\d+)\s*$", line)
        if spaced:
            ch_num = int(spaced.group(1))
            next_line = clean_title(lines[i + 1]) if i + 1 < len(lines) else f"Chapter {ch_num}"
            page_no = None
            if i + 2 < len(lines) and re.fullmatch(r"\d{1,4}", lines[i + 2]):
                page_no = int(lines[i + 2])
            append_chapter(ch_num, next_line, page_no)
            i += 3
            continue

        split_heading = re.match(r"^(?:[Cc]hapter|[Uu]nit|[Ll]esson)\s+(\d+)\s*$", line)
        if split_heading:
            ch_num = int(split_heading.group(1))
            next_line = clean_title(lines[i + 1]) if i + 1 < len(lines) else ""
            page_no = None
            if i + 2 < len(lines) and re.fullmatch(r"\d{1,4}", lines[i + 2]):
                page_no = int(lines[i + 2])
            append_chapter(ch_num, next_line, page_no)
            i += 3
            continue

        patterns = [
            r"^[Cc]hapter\s+(\d+)\s*[:\-]?\s*([A-Za-z][^\n]{2,90}?)(?:\s+(\d{1,4}))?\s*$",
            r"^[Uu]nit\s+(\d+)\s*[:\-]?\s*([A-Za-z][^\n]{2,90}?)(?:\s+(\d{1,4}))?\s*$",
            r"^[Ll]esson\s+(\d+)\s*[:\-]?\s*([A-Za-z][^\n]{2,90}?)(?:\s+(\d{1,4}))?\s*$",
            r"^CHAPTER\s+(\d+)\s*[-:]?\s*([A-Z][A-Z\s]{2,90}?)(?:\s+(\d{1,4}))?\s*$",
            r"^(\d{1,2})[\.\)]?\s+([A-Z][A-Za-z,\-\s]{2,90}?)(?:\s+(\d{1,4}))?\s*$",
        ]

        matched = False
        for pattern in patterns:
            match = re.match(pattern, line)
            if not match:
                continue

            ch_num = int(match.group(1))
            raw_title = match.group(2).title() if pattern.startswith("^CHAPTER") else match.group(2)
            ch_title = clean_title(raw_title)
            page_no = int(match.group(3)) if match.lastindex and match.lastindex >= 3 and match.group(3) else None
            append_chapter(ch_num, ch_title, page_no)
            matched = True
            break

        if matched:
            i += 1
            continue

        if chapters:
            current_chapter = chapters[-1]
            ch_num = current_chapter["number"]

            topic_match = re.match(
                rf"^({ch_num}\.\d+)\s+([A-Za-z][^\n]{{2,90}}?)(?:\s+\d{{1,4}})?\s*$",
                line,
            )
            if topic_match:
                topic_num = topic_match.group(1)
                topic_title = clean_title(topic_match.group(2))
                if is_valid_heading(topic_title):
                    current_chapter["topics"].append(
                        {
                            "number": topic_num,
                            "title": f"{topic_num} {topic_title}",
                            "subtopics": [],
                            "keywords": [],
                        }
                    )
                i += 1
                continue

            subtopic_match = re.match(
                rf"^({ch_num}\.\d+\.\d+)\s+([A-Za-z][^\n]{{2,90}}?)(?:\s+\d{{1,4}})?\s*$",
                line,
            )
            if subtopic_match:
                subtopic_num = subtopic_match.group(1)
                subtopic_title = clean_title(subtopic_match.group(2))
                if is_valid_heading(subtopic_title):
                    parent_num = ".".join(subtopic_num.split(".")[:2])
                    parent_topic = next(
                        (topic for topic in current_chapter["topics"] if topic.get("number") == parent_num),
                        None,
                    )
                    if parent_topic:
                        parent_topic["subtopics"].append(
                            {
                                "number": subtopic_num,
                                "title": f"{subtopic_num} {subtopic_title}",
                                "keywords": [],
                            }
                        )
                i += 1
                continue

        i += 1

    return sorted(chapters, key=lambda item: item["number"])



# def extract_chapters_with_llm(contents_text):
#     prompt = f"""You are analyzing a NCERT textbook Contents page.

# Extract ONLY the chapter list. Return a JSON array like:
# [
#   {{\"number\": 1, \"title\": \"Chapter 1: Nutrition in Plants\"}},
#   {{\"number\": 2, \"title\": \"Chapter 2: Nutrition in Animals\"}}
# ]

# Rules:
# - Only real chapters
# - Remove page numbers from titles
# - Return ONLY valid JSON array, nothing else

# Contents page text:
# {contents_text[:3000]}"""

#     try:
#         text = call_llm(prompt)
#         text = re.sub(r"```json|```", "", text).strip()
#         json_match = re.search(r"\[.*?\]", text, re.DOTALL)
#         if not json_match:
#             return []

#         chapters = json.loads(json_match.group())
#         cleaned = []
#         seen_numbers = set()
#         for chapter in chapters:
#             if not isinstance(chapter, dict):
#                 continue
#             number = chapter.get("number")
#             title = clean_title(str(chapter.get("title", "")))
#             if isinstance(number, int) and number not in seen_numbers and is_valid_heading(title):
#                 cleaned.append({"number": number, "title": title})
#                 seen_numbers.add(number)
#         return sorted(cleaned, key=lambda item: item["number"])
#     except Exception as e:
#         print(f"   Warning: chapters LLM failed: {e}")
#         return []


def fallback_body_scan(full_text):
    chapters = []
    seen_numbers = set()
    patterns = [
        r"(?:^|\n)[Cc]hapter\s+(\d+)\s*[:\-]?\s*([A-Za-z][^\n]{2,90})",
        r"(?:^|\n)[Uu]nit\s+(\d+)\s*[:\-]?\s*([A-Za-z][^\n]{2,90})",
        r"(?:^|\n)(\d{1,2})[\.\)]\s+([A-Z][A-Za-z,\-\s]{2,90})",
    ]

    for pattern in patterns:
        for match in re.finditer(pattern, full_text):
            number = int(match.group(1))
            title = clean_title(match.group(2))
            if 1 <= number <= 30 and number not in seen_numbers and is_valid_heading(title):
                chapters.append({"number": number, "title": f"Chapter {number}: {title}", "topics": []})
                seen_numbers.add(number)

    return sorted(chapters, key=lambda item: item["number"])


def make_synthetic_chapters(pages, subject_name):
    page_count = len(pages)
    if page_count == 0:
        return []

    chunk_size = max(8, min(20, page_count // 6 or 8))
    chapters = []
    chapter_num = 1

    for start in range(0, page_count, chunk_size):
        chunk_pages = pages[start:start + chunk_size]
        body = "\n".join(page["text"] for page in chunk_pages).strip()
        if len(body) < 200:
            continue
        chapters.append(
            {
                "number": chapter_num,
                "title": f"Chapter {chapter_num}: {subject_name} Section {chapter_num}",
                "topics": [],
                "body": body[:18000],
            }
        )
        chapter_num += 1

    return chapters


def split_paragraphs(text):
    paragraphs = []
    current = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            if current:
                paragraph = " ".join(current).strip()
                if len(paragraph) > 80:
                    paragraphs.append(paragraph)
                current = []
            continue
        current.append(line)

    if current:
        paragraph = " ".join(current).strip()
        if len(paragraph) > 80:
            paragraphs.append(paragraph)

    return paragraphs


def normalize_readable_text(raw_text):
    lines = [line.rstrip() for line in raw_text.splitlines()]
    merged = []
    current = ""

    def flush_current():
        nonlocal current
        if current.strip():
            merged.append(re.sub(r"\s+", " ", current).strip())
        current = ""

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            flush_current()
            continue

        clean_line = line.replace("\u2009", " ")
        clean_line = re.sub(r"\s+", " ", clean_line).strip()

        if not current:
            current = clean_line
            continue

        prev = current.rstrip()
        line_is_heading = maybe_heading(clean_line) and len(clean_line.split()) <= 8
        prev_is_heading = maybe_heading(prev) and len(prev.split()) <= 8
        prev_ends_hard = prev.endswith((".", "!", "?", ":", ";"))
        next_starts_lower = clean_line[:1].islower()
        next_is_continuation = next_starts_lower or clean_line[:1] in {",", ".", ")", "]"}
        prev_hyphen = prev.endswith("-")

        if line_is_heading or prev_is_heading:
            flush_current()
            current = clean_line
            continue

        if prev_hyphen:
            current = prev[:-1] + clean_line
            continue

        if not prev_ends_hard or next_is_continuation:
            current = prev + " " + clean_line
        else:
            flush_current()
            current = clean_line

    flush_current()
    return "\n".join(merged)


def maybe_heading(line):
    line = clean_title(line)
    if not is_valid_heading(line):
        return False
    if len(line.split()) > 10:
        return False
    if line.endswith("."):
        return False
    if sum(ch.islower() for ch in line) > 0 and len(re.findall(r"[.!?]", line)) > 0:
        return False
    return True


def normalize_display_title(text):
    text = clean_title(text)
    text = re.sub(r"^\d+(?:\.\d+)*\s*", "", text).strip()
    return text


def normalize_title_key(text):
    normalized = normalize_display_title(text).lower()
    normalized = re.sub(r"[^a-z0-9\s]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def titles_too_similar(left, right):
    left_key = normalize_title_key(left)
    right_key = normalize_title_key(right)
    if not left_key or not right_key:
        return False
    if left_key == right_key:
        return True

    left_words = [word for word in left_key.split() if word not in STOPWORDS]
    right_words = [word for word in right_key.split() if word not in STOPWORDS]
    if not left_words or not right_words:
        return False

    overlap = set(left_words) & set(right_words)
    ratio = len(overlap) / max(1, min(len(left_words), len(right_words)))
    return ratio >= 0.7


def sanitize_topic_title(title):
    cleaned = normalize_display_title(title)
    cleaned = re.sub(r"^(chapter|unit|lesson)\s*\d+\s*[:\-]?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^\d+(?:\.\d+)*\s*", "", cleaned).strip()
    return cleaned


def should_skip_hierarchy_title(title, parent_title=None, chapter_title=None):
    cleaned = sanitize_topic_title(title)
    if not cleaned or not is_valid_heading(cleaned):
        return True

    lowered = cleaned.lower()
    key = normalize_title_key(cleaned)
    words = [word for word in key.split() if word]
    if lowered in {"chapter", "unit", "lesson"}:
        return True
    if re.match(r"^(chapter|unit|lesson)\b", lowered):
        return True

    noisy_fragments = {
        "ganita prakash",
        "grade 7",
        "figure it out",
        "exercise",
        "summary",
        "examples",
        "example",
        "activity",
    }

    if lowered in noisy_fragments:
        return True
    if any(fragment in lowered for fragment in noisy_fragments):
        return True

    if len(cleaned) < 4 or len(cleaned.split()) > 9:
        return True

    if cleaned.endswith(("in", "of", "and", "or", "to", "for", "with", "from", "on", "at", "by")):
        return True

    if re.search(r"[=<>]", cleaned):
        return True

    if re.search(r"\b(page|fig|table|class|grade|worksheet)\b", lowered):
        return True

    if sum(ch.isdigit() for ch in cleaned) > max(2, len(cleaned) // 6):
        return True

    if re.search(r"[+\-×÷*/]", cleaned) and parent_title:
        return True

    if re.fullmatch(r"[\W_]*[A-Za-z]?[\W_\d]*", cleaned):
        return True

    if words and all(word in STOPWORDS or word in GENERIC_TOPIC_WORDS for word in words):
        return True

    if parent_title:
        if len(words) < 2 or len(words) > 6:
            return True
        if re.search(r"\b(cm|mm|km|kg|ml|lakh|crore|hour|hours|year|years|times?)\b", key):
            return True
        if sum(ch.isdigit() for ch in cleaned) > 0:
            return True
        if re.search(r"^[a-z]\b", cleaned.lower()):
            return True
        if cleaned.endswith(("is", "are", "was", "were", "be", "been", "being", "we", "you", "they", "it")):
            return True
        if words and words[0] in {"figure", "example", "activity", "step", "let", "now", "here", "thus", "suppose"}:
            return True
        if words and words[-1] in {"is", "are", "was", "were", "we", "you", "they", "it", "here", "there"}:
            return True

    if looks_like_running_text(cleaned):
        return True

    if parent_title and titles_too_similar(cleaned, parent_title):
        return True
    if chapter_title and titles_too_similar(cleaned, chapter_title):
        return True

    return False


def build_label_from_keywords(keywords, fallback):
    filtered = []
    for word in keywords:
        clean = clean_title(str(word)).lower()
        if not clean or clean in STOPWORDS or clean in GENERIC_TOPIC_WORDS:
            continue
        if clean not in filtered:
            filtered.append(clean)

    if not filtered:
        return fallback

    return " ".join(word.title() for word in filtered[:3])


def extract_title_candidates(text):
    candidates = []
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    for line in lines[:12]:
        normalized = normalize_display_title(line)
        if maybe_heading(normalized) and len(normalized.split()) <= 8:
            lowered = normalized.lower()
            if lowered not in SKIP_TITLES and lowered not in STOPWORDS:
                candidates.append(normalized)

    sentences = re.split(r"(?<=[.!?])\s+", text)
    for sentence in sentences[:4]:
        words = re.findall(r"[A-Za-z][A-Za-z\-]{2,}", sentence)
        phrase = []
        for word in words:
            lower = word.lower()
            if lower in STOPWORDS or lower in GENERIC_TOPIC_WORDS:
                continue
            phrase.append(word)
            if len(phrase) == 4:
                break
        if phrase:
            candidates.append(" ".join(word.title() for word in phrase))

    deduped = []
    seen = set()
    for candidate in candidates:
        normalized = normalize_display_title(candidate)
        key = normalized.lower()
        if normalized and key not in seen:
            deduped.append(normalized)
            seen.add(key)

    return deduped


def choose_best_title(text, fallback):
    candidates = extract_title_candidates(text)
    for candidate in candidates:
        words = [word.lower() for word in candidate.split()]
        useful = [word for word in words if word not in STOPWORDS and word not in GENERIC_TOPIC_WORDS]
        if useful:
            return candidate
    return fallback


def choose_subtopic_label(text, parent_title, fallback):
    lines = [clean_title(line.strip()) for line in text.splitlines() if line.strip()]
    candidates = []

    for line in lines[:6]:
        normalized = sanitize_topic_title(line)
        if not normalized:
            continue
        if maybe_heading(normalized) and 2 <= len(normalized.split()) <= 6:
            candidates.append(normalized)

    title_candidates = extract_title_candidates(text)
    for candidate in title_candidates:
        normalized = sanitize_topic_title(candidate)
        if normalized and 2 <= len(normalized.split()) <= 5:
            candidates.append(normalized)

    for candidate in candidates:
        lowered = normalize_title_key(candidate)
        if not lowered:
            continue
        if titles_too_similar(candidate, parent_title):
            continue
        if re.search(r"\b(cm|mm|km|kg|ml|lakh|crore|hours?|years?)\b", lowered):
            continue
        if re.search(r"[=<>]", candidate):
            continue
        if sum(ch.isdigit() for ch in candidate) > 0:
            continue
        if looks_like_running_text(candidate):
            continue
        if heading_score(candidate) < 4:
            continue
        return candidate

    return fallback

def looks_like_running_text(line):
    line = line.strip()
    if not line:
        return True
    if len(line.split()) > 12:
        return True
    if re.search(r"[.!?;:]\s", line):
        return True
    lower_words = sum(1 for word in line.split() if word[:1].islower())
    return lower_words >= max(3, len(line.split()) // 2)


def heading_score(line):
    text = clean_title(line)
    if not text:
        return -10

    score = 0
    words = text.split()
    word_count = len(words)

    if 1 <= word_count <= 8:
        score += 3
    elif word_count <= 10:
        score += 1
    else:
        score -= 3

    if re.match(r"^\d+(?:\.\d+)*\s+", text):
        score += 4

    if text.isupper():
        score += 3

    title_case_words = sum(1 for word in words if word[:1].isupper())
    if word_count and title_case_words >= max(1, int(word_count * 0.7)):
        score += 2

    if text.endswith("."):
        score -= 3

    if looks_like_running_text(text):
        score -= 4

    lowered = normalize_title_key(text)
    if lowered in SKIP_TITLES:
        score -= 5

    return score


def is_probable_topic_heading(line, ch_num):
    text = clean_title(line)
    if not is_valid_heading(text):
        return False

    if heading_score(text) < 3:
        return False

    numbered_patterns = [
        rf"^{ch_num}\.\d+\s+.+$",
        rf"^{ch_num}\.\d+\.\d+\s+.+$",
    ]
    for pattern in numbered_patterns:
        if re.match(pattern, text):
            return True

    if re.match(r"^[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z0-9,\-\(\)]{1,20}){1,7}$", text):
        return True

    if re.match(r"^[A-Z][A-Z\s,\-]{4,60}$", text):
        return True

    return heading_score(text) >= 5



def get_chapter_body(
    pages,
    ch_num,
    next_ch_num=None,
    ch_title=None,
    next_ch_title=None,
    ch_page_no=None,
    next_ch_page_no=None,
):
    bare_title = ch_title.split(":", 1)[1].strip() if ch_title and ":" in ch_title else (ch_title or "")
    bare_next_title = (
        next_ch_title.split(":", 1)[1].strip()
        if next_ch_title and ":" in next_ch_title
        else (next_ch_title or "")
    )

    FRONT_MATTER_TERMS = {
        "contents",
        "table of contents",
        "foreword",
        "about the book",
        "note to the teacher",
        "a note to students",
        "acknowledgements",
        "acknowledgment",
        "preface",
        "introduction",
    }

    def normalize_page_text(text):
        text = text.replace("\u2009", " ")
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def normalize_key(text):
        text = normalize_page_text(text).lower()
        text = re.sub(r"[^a-z0-9\s]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def is_front_matter(page_text, page_index):
        lowered = normalize_key(page_text)
        if page_index < 8:
            return True
        hits = sum(1 for term in FRONT_MATTER_TERMS if term in lowered)
        chapter_refs = len(re.findall(r"\bchapter\s+\d+\b", lowered))
        return hits >= 2 or chapter_refs >= 3

    def extract_printed_page_numbers(page_text):
        numbers = []
        lines = [line.strip() for line in page_text.splitlines() if line.strip()]

        for line in lines[:3] + lines[-3:]:
            if re.fullmatch(r"\d{1,4}", line):
                value = int(line)
                if 1 <= value <= 1000:
                    numbers.append(value)

        return sorted(set(numbers))

    def title_phrase_in_page(page_text, title_text):
        if not title_text:
            return False
        return normalize_key(title_text) in normalize_key(page_text)

    def title_word_overlap(page_text, title_text):
        if not title_text:
            return 0

        title_words = {
            word
            for word in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", title_text.lower())
            if word not in STOPWORDS and word not in GENERIC_TOPIC_WORDS
        }
        page_words = set(re.findall(r"[A-Za-z][A-Za-z\-]{2,}", page_text.lower()))
        return len(title_words & page_words)

    def has_section_marker(page_text, chapter_number):
        patterns = [
            rf"\b{chapter_number}\.\d+\b",
            rf"\b{chapter_number}\.\d+\.\d+\b",
        ]
        top_lines = [line.strip() for line in page_text.splitlines() if line.strip()][:12]
        return any(re.search(pattern, line) for line in top_lines for pattern in patterns)

    def start_page_score(page_text, page_index, chapter_number, chapter_title, printed_page_no=None):
        normalized = normalize_page_text(page_text)
        score = 0

        if is_front_matter(page_text, page_index):
            return -100

        if title_phrase_in_page(normalized, chapter_title):
            score += 40

        overlap = title_word_overlap(normalized, chapter_title)
        score += min(18, overlap * 4)

        if re.search(rf"\bchapter\s+{chapter_number}\b", normalized, re.IGNORECASE):
            score += 12

        if has_section_marker(normalized, chapter_number):
            score += 10

        top_lines = [line.strip() for line in page_text.splitlines() if line.strip()][:12]
        heading_hits = sum(1 for line in top_lines if maybe_heading(clean_title(line)))
        score += min(8, heading_hits)

        printed_numbers = extract_printed_page_numbers(page_text)
        if printed_page_no is not None:
            if printed_page_no in printed_numbers:
                score += 14
            elif any(abs(num - printed_page_no) <= 1 for num in printed_numbers):
                score += 10

        if len(normalized) < 200:
            score -= 5

        return score

    def find_title_anchor(chapter_number, chapter_title, printed_page_no=None, min_index=0):
        start_limit = min_index
        end_limit = len(pages)

        if printed_page_no is not None:
            pivot_index = None
            for index in range(min_index, len(pages)):
                if is_front_matter(pages[index]["text"], index):
                    continue
                printed_numbers = extract_printed_page_numbers(pages[index]["text"])
                if any(abs(num - printed_page_no) <= 2 for num in printed_numbers):
                    pivot_index = index
                    break

            if pivot_index is not None:
                start_limit = max(min_index, pivot_index - 4)
                end_limit = min(len(pages), pivot_index + 24)

        scored = []

        for index in range(start_limit, end_limit):
            page_text = pages[index]["text"]
            score = start_page_score(page_text, index, chapter_number, chapter_title, printed_page_no)
            exactish = title_phrase_in_page(page_text, chapter_title) or has_chapter_heading(page_text, chapter_number)
            scored.append((index, score, exactish))

        if not scored:
            return None, -1000

        exact_matches = [(index, score) for index, score, exactish in scored if exactish]
        candidate_pool = exact_matches if exact_matches else [(index, score) for index, score, _ in scored]

        best_score = max(score for _, score in candidate_pool)
        threshold = best_score - 6
        eligible = [(index, score) for index, score in candidate_pool if score >= threshold]
        eligible.sort(key=lambda item: (item[0], -item[1]))
        best_index = eligible[0][0]
        return best_index, best_score

    def has_chapter_heading(page_text, chapter_number):
        normalized = normalize_page_text(page_text)
        return bool(re.search(rf"\bchapter\s+{chapter_number}\b", normalized, re.IGNORECASE))

    def adjust_start(anchor_index, chapter_number, chapter_title):
        if anchor_index is None:
            return None

        start_index = anchor_index
        prev_index = anchor_index - 1
        if prev_index >= 0:
            prev_text = pages[prev_index]["text"]
            if not is_front_matter(prev_text, prev_index):
                if (
                    has_section_marker(prev_text, chapter_number)
                    or has_chapter_heading(prev_text, chapter_number)
                    or title_word_overlap(prev_text, chapter_title) >= 2
                ):
                    start_index = prev_index

        prev_prev_index = anchor_index - 2
        if prev_prev_index >= 0:
            prev_prev_text = pages[prev_prev_index]["text"]
            if not is_front_matter(prev_prev_text, prev_prev_index):
                if has_section_marker(prev_prev_text, chapter_number):
                    start_index = prev_prev_index

        return start_index

    start_anchor, start_score = find_title_anchor(ch_num, bare_title, ch_page_no)
    if start_anchor is None or start_score < 18:
        return ""

    start_index = adjust_start(start_anchor, ch_num, bare_title)
    if start_index is None:
        return ""

    end_index = len(pages)
    if next_ch_num is not None:
        next_anchor, next_score = find_title_anchor(next_ch_num, bare_next_title, next_ch_page_no, min_index=start_index + 1)
        if next_anchor is not None and next_score >= 18:
            next_start = adjust_start(next_anchor, next_ch_num, bare_next_title)
            if next_start is not None and next_start > start_index:
                end_index = next_start

    chapter_pages = pages[start_index:end_index]
    body = "\n".join(page["text"] for page in chapter_pages).strip()
    return body[:40000]


def merge_topic_lists(base_topics, extra_topics):
    merged = []
    seen = {}

    for topic in base_topics + extra_topics:
        title = sanitize_topic_title(topic.get("title", "").strip())
        if not title:
            continue

        key = (topic.get("number") or title).lower()
        if key not in seen:
            clone = {
                "number": topic.get("number"),
                "title": title,
                "subtopics": list(topic.get("subtopics", []) or []),
                "keywords": list(topic.get("keywords", []) or []),
                "children": list(topic.get("children", []) or []),
            }
            seen[key] = clone
            merged.append(clone)
            continue

        existing = seen[key]
        existing["keywords"] = list(dict.fromkeys(existing["keywords"] + list(topic.get("keywords", []) or [])))
        existing["children"] = existing.get("children", []) + list(topic.get("children", []) or [])

        existing_subs = {sub.get("title", "").strip().lower() for sub in existing["subtopics"]}
        for subtopic in topic.get("subtopics", []) or []:
            sub_title = subtopic.get("title", "").strip()
            if sub_title and sub_title.lower() not in existing_subs:
                existing["subtopics"].append(subtopic)
                existing_subs.add(sub_title.lower())

    return merged


# def normalize_relation_name(value, default="HAS_SUBTOPIC"):
#     relation = str(value or default).strip().upper().replace(" ", "_").replace("-", "_")
#     return relation if relation in ALLOWED_LLM_RELATIONS else default


# def flatten_llm_children(parent_title, children, relations, entities, chapter_title=None):
#     for child in children or []:
#         if not isinstance(child, dict):
#             continue

#         child_title = sanitize_topic_title(str(child.get("title", "")).strip())
#         if not child_title:
#             continue
#         if should_skip_hierarchy_title(child_title, parent_title=parent_title, chapter_title=chapter_title):
#             continue

#         relation = normalize_relation_name(child.get("relation"), "HAS_SUBTOPIC")
#         relations.append((parent_title, relation, child_title))
#         entities.add(child_title)

#         for keyword in child.get("keywords", []) or []:
#             kw = clean_title(str(keyword).strip())
#             if kw and len(kw) > 2 and not titles_too_similar(kw, child_title):
#                 relations.append((child_title, "HAS_KEYWORD", kw))
#                 entities.add(kw)

#         flatten_llm_children(child_title, child.get("children", []) or [], relations, entities, chapter_title)


def scan_body_for_topics(chapter_text, ch_num, existing_topics=None):
    topics = []
    topic_map = {}
    seen_titles = set()
    lines = [line.strip() for line in chapter_text.splitlines() if line.strip()]
    current_topic = None

    banned_heading_fragments = {
        "ganita prakash",
        "grade 7",
        "figure it out",
        "exercise",
        "chapter summary",
    }

    def clean_heading_candidate(text):
        text = clean_title(text)
        text = re.sub(r"\s*\|\s*grade\s*\d+\s*$", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*grade\s*\d+\s*$", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*fig\.?\s*\d+(?:\.\d+)?\s*$", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s+", " ", text).strip(" -:\t")
        return text

    def is_noisy_heading(text):
        cleaned = clean_heading_candidate(text)
        lowered = normalize_title_key(cleaned)
        if not cleaned:
            return True
        if lowered in banned_heading_fragments:
            return True
        if any(fragment in lowered for fragment in banned_heading_fragments):
            return True
        if len(cleaned) < 4 or len(cleaned.split()) > 9:
            return True
        if cleaned.endswith(("=", "+", "-", "×", "*", "/", "÷", ",")):
            return True
        if re.search(r"\b(page|fig|table|class|grade)\b", lowered):
            return True
        if re.search(r"[=<>]", cleaned):
            return True
        if sum(ch.isdigit() for ch in cleaned) > max(2, len(cleaned) // 6):
            return True
        if looks_like_running_text(cleaned):
            return True
        return False

    def register_seen(title):
        key = sanitize_topic_title(title).lower()
        if key:
            seen_titles.add(key)
        return key

    for topic in existing_topics or []:
        topic_copy = {
            "number": topic.get("number"),
            "title": topic.get("title", "").strip(),
            "subtopics": list(topic.get("subtopics", []) or []),
            "keywords": list(topic.get("keywords", []) or []),
        }
        topic_title = topic_copy["title"]
        if topic_title:
            cleaned_title = clean_heading_candidate(topic_title)
            if cleaned_title and not is_noisy_heading(cleaned_title):
                topic_copy["title"] = topic_copy["number"] + " " + cleaned_title if topic_copy.get("number") else cleaned_title
                register_seen(topic_copy["title"])
                topics.append(topic_copy)
        topic_number = topic_copy.get("number")
        if topic_number:
            topic_map[topic_number] = topic_copy

    for raw_line in lines:
        line = clean_heading_candidate(raw_line)
        if not line:
            continue

        sub_match = re.match(rf"^({ch_num}\.\d+\.\d+)\s+(.+)$", line)
        if sub_match:
            sub_num = sub_match.group(1)
            parent_num = ".".join(sub_num.split(".")[:2])
            sub_title = clean_heading_candidate(sub_match.group(2))
            sub_key = sanitize_topic_title(sub_title).lower()
            if (
                parent_num in topic_map
                and is_valid_heading(sub_title)
                and not is_noisy_heading(sub_title)
                and sub_key not in seen_titles
            ):
                topic_map[parent_num]["subtopics"].append({
                    "number": sub_num,
                    "title": f"{sub_num} {sub_title}",
                    "keywords": [],
                })
                seen_titles.add(sub_key)
            continue

        topic_match = re.match(rf"^({ch_num}\.\d+)\s+(.+)$", line)
        if topic_match:
            topic_num = topic_match.group(1)
            topic_title = clean_heading_candidate(topic_match.group(2))
            topic_key = sanitize_topic_title(topic_title).lower()
            if (
                is_valid_heading(topic_title)
                and not is_noisy_heading(topic_title)
                and topic_key not in seen_titles
            ):
                topic = {
                    "number": topic_num,
                    "title": f"{topic_num} {topic_title}",
                    "subtopics": [],
                    "keywords": [],
                }
                topics.append(topic)
                topic_map[topic_num] = topic
                seen_titles.add(topic_key)
                current_topic = topic
            continue

        if not is_probable_topic_heading(line, ch_num):
            continue

        heading = clean_heading_candidate(line.title() if line.isupper() else line)
        heading_key = sanitize_topic_title(heading).lower()
        if heading_key in seen_titles or is_noisy_heading(heading):
            continue

        score = heading_score(heading)
        if current_topic is not None and score >= 6:
            current_topic["subtopics"].append({
                "number": None,
                "title": heading,
                "keywords": [],
            })
        elif score >= 7:
            topic = {
                "number": None,
                "title": heading,
                "subtopics": [],
                "keywords": [],
            }
            topics.append(topic)
            current_topic = topic

        seen_titles.add(heading_key)

    return topics[:20]


def synthesize_topics_from_paragraphs(chapter_text, chapter_num):
    paragraphs = split_paragraphs(chapter_text)
    topics = []
    if len(paragraphs) < 2:
        return topics

    topic_count = min(4, max(1, len(paragraphs) // 4))
    group_size = max(2, len(paragraphs) // topic_count)

    for topic_index in range(topic_count):
        start = topic_index * group_size
        end = len(paragraphs) if topic_index == topic_count - 1 else min(len(paragraphs), start + group_size)
        group = paragraphs[start:end]
        if not group:
            continue

        source_text = " ".join(group[:2])
        first_keywords = extract_keywords(source_text, limit=5, exclude_terms=[f"Chapter {chapter_num}"])
        topic_fallback = build_label_from_keywords(first_keywords, f"Section {topic_index + 1}")
        topic_label = choose_best_title(source_text, topic_fallback)

        if topic_label.lower().startswith("section"):
            continue

        subtopics = []
        for sub_index, paragraph in enumerate(group[:2], start=1):
            sub_keywords = extract_keywords(paragraph, limit=4, exclude_terms=[topic_label])
            sub_fallback = build_label_from_keywords(sub_keywords, f"Point {topic_index + 1}.{sub_index}")
            sub_label = choose_best_title(paragraph, sub_fallback)

            if titles_too_similar(topic_label, sub_label):
                continue

            if sub_label.lower().startswith("point"):
                continue

            subtopics.append(
                {
                    "number": f"{chapter_num}.{topic_index + 1}.{sub_index}",
                    "title": f"{chapter_num}.{topic_index + 1}.{sub_index} {sub_label}",
                    "keywords": extract_keywords(paragraph, limit=5, exclude_terms=[topic_label, sub_label]),
                }
            )

        topics.append(
            {
                "number": f"{chapter_num}.{topic_index + 1}",
                "title": f"{chapter_num}.{topic_index + 1} {topic_label}",
                "subtopics": subtopics,
                "keywords": extract_keywords(source_text, limit=5, exclude_terms=[topic_label]),
            }
        )

    return topics



def ensure_subtopics_for_topics(topics, chapter_text, chapter_num, chapter_title=None):
    enriched = []
    paragraphs = split_paragraphs(chapter_text)

    def valid_generated_subtopic(label, parent_title):
        cleaned = sanitize_topic_title(label)
        lowered = normalize_title_key(cleaned)
        if not cleaned:
            return False
        if should_skip_hierarchy_title(cleaned, parent_title=parent_title, chapter_title=chapter_title):
            return False
        if len(cleaned.split()) < 2 or len(cleaned.split()) > 7:
            return False
        if cleaned.lower().startswith("subsection"):
            return False
        if titles_too_similar(parent_title, cleaned):
            return False
        if re.search(r"[=<>]", cleaned):
            return False
        if re.fullmatch(r"[\d\s\W_]+", cleaned):
            return False
        if re.search(r"\b(cm|mm|km|kg|ml|lakh|crore|hours?|years?|times?)\b", lowered):
            return False
        if sum(ch.isdigit() for ch in cleaned) > 0:
            return False
        if looks_like_running_text(cleaned):
            return False
        if heading_score(cleaned) < 4:
            return False
        return True

    def looks_like_named_entity_phrase(label):
        words = [word for word in sanitize_topic_title(label).split() if word]
        if not (2 <= len(words) <= 4):
            return False
        if not all(word[:1].isupper() for word in words if word[:1].isalpha()):
            return False
        lowered = [word.lower() for word in words]
        generic_verbs = {"is", "are", "was", "were", "using", "use", "helps", "help", "called", "making", "make"}
        return not any(word in generic_verbs for word in lowered)

    def extract_explicit_subtopics(section_text, parent_topic):
        found = []
        seen = set()
        parent_number = parent_topic.get("number")
        lines = [line.strip() for line in section_text.splitlines() if line.strip()]

        patterns = []
        if parent_number:
            patterns.append(rf"^({re.escape(parent_number)}\.\d+)\s+(.+)$")
            patterns.append(rf"^({re.escape(parent_number)}\.\d+\.\d+)\s+(.+)$")
        patterns.extend(
            [
                r"^\d+\.\d+\.\d+\s+(.+)$",
                r"^([A-Z][A-Za-z][A-Za-z\-\(\)]{1,20}(?:\s+[A-Z][A-Za-z\-\(\)]{1,20}){1,3})\s*:$",
                r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})$",
                r"^([A-Z][a-z]+(?:\s+[a-z][A-Za-z\-]+){1,3})$",
            ]
        )

        merged_lines = []
        idx = 0
        while idx < len(lines):
            current = lines[idx]
            if idx + 1 < len(lines):
                next_line = lines[idx + 1]
                if current.isupper() and next_line.isupper():
                    merged_lines.append(f"{current} {next_line}")
                    idx += 2
                    continue
            merged_lines.append(current)
            idx += 1

        for line in merged_lines[:80]:
            candidate_number = None
            candidate_title = None

            for pattern in patterns:
                match = re.match(pattern, line)
                if not match:
                    continue
                if match.lastindex and match.lastindex >= 2:
                    candidate_number = match.group(1)
                    candidate_title = match.group(2)
                else:
                    candidate_title = match.group(1)
                break

            if not candidate_title:
                continue

            candidate_title = sanitize_topic_title(candidate_title)
            key = normalize_title_key(candidate_title)
            if key in seen:
                continue
            if parent_topic.get("title") and titles_too_similar(candidate_title, parent_topic.get("title")):
                continue
            if chapter_title and titles_too_similar(candidate_title, chapter_title):
                continue
            if not looks_like_named_entity_phrase(candidate_title) and heading_score(candidate_title) < 5:
                continue
            if not valid_generated_subtopic(candidate_title, parent_topic.get("title", "")):
                continue

            found.append(
                {
                    "number": candidate_number,
                    "title": f"{candidate_number} {candidate_title}".strip() if candidate_number else candidate_title,
                    "keywords": [],
                }
            )
            seen.add(key)

            if len(found) >= 4:
                break

        return found

    for index, topic in enumerate(topics, start=1):
        topic_copy = {
            "number": topic.get("number"),
            "title": topic.get("title", ""),
            "subtopics": list(topic.get("subtopics", []) or []),
            "keywords": list(topic.get("keywords", []) or []),
        }

        if not topic_copy["subtopics"]:
            next_topic_title = topics[index].get("title") if index < len(topics) else None
            base_text = get_section_text(chapter_text, topic_copy["title"], next_topic_title)
            explicit_subtopics = extract_explicit_subtopics(base_text, topic_copy)
            if explicit_subtopics:
                topic_copy["subtopics"].extend(explicit_subtopics)
                enriched.append(topic_copy)
                continue

            topic_paragraphs = split_paragraphs(base_text) or paragraphs[index - 1:index + 1]
            generated = 0
            for sub_index, paragraph in enumerate(topic_paragraphs[:4], start=1):
                candidate_lines = [line.strip() for line in paragraph.splitlines() if line.strip()]
                explicit_heading = None
                for line in candidate_lines[:3]:
                    line_clean = sanitize_topic_title(line)
                    if valid_generated_subtopic(line_clean, topic_copy["title"]) and maybe_heading(line_clean):
                        explicit_heading = line_clean
                        break

                sub_keywords = extract_keywords(paragraph, limit=4, exclude_terms=[topic_copy["title"]])
                sub_fallback = build_label_from_keywords(sub_keywords, f"Subsection {index}.{sub_index}")
                sub_label = explicit_heading or choose_subtopic_label(
                    paragraph,
                    topic_copy["title"],
                    sub_fallback,
                )
                if not explicit_heading and titles_too_similar(topic_copy["title"], sub_label):
                    alt_keywords = extract_keywords(paragraph, limit=6, exclude_terms=[topic_copy["title"], sub_label])
                    sub_label = build_label_from_keywords(alt_keywords, f"Subsection {index}.{sub_index}")
                if not valid_generated_subtopic(sub_label, topic_copy["title"]):
                    continue
                if not looks_like_named_entity_phrase(sub_label):
                    continue

                topic_copy["subtopics"].append(
                    {
                        "number": f"{chapter_num}.{index}.{sub_index}",
                        "title": f"{chapter_num}.{index}.{sub_index} {sub_label}",
                        "keywords": extract_keywords(paragraph, limit=6, exclude_terms=[topic_copy["title"], sub_label]),
                    }
                )
                generated += 1
                if generated >= 2:
                    break

        enriched.append(topic_copy)

    return enriched


def get_section_text(chapter_text, title, next_title=None):
    start = chapter_text.find(title)
    if start == -1:
        short_title = title.split(" ", 1)[0]
        start = chapter_text.find(short_title)
    if start == -1:
        return chapter_text[:1200]

    end = min(len(chapter_text), start + 1200)
    if next_title:
        next_start = chapter_text.find(next_title, start + len(title))
        if next_start != -1:
            end = next_start
    return chapter_text[start:end]


def extract_keywords(text, limit=6, exclude_terms=None):
    generic_keywords = {
        "figure", "activity", "chapter", "chapters", "grade", "textbook", "curiosity",
        "ganita", "prakash", "example", "examples", "exercise", "exercises",
        "question", "questions", "answer", "answers", "table", "tables",
        "student", "students", "teacher", "teachers", "school", "page",
        "pages", "lesson", "lessons", "unit", "units", "topic", "topics",
        "section", "sections", "part", "parts", "thing", "things", "way",
        "ways", "let", "lets", "look", "using", "used", "use", "make",
        "makes", "made", "find", "found", "show", "shown", "take", "taken",
        "given", "different", "following", "below", "above", "also", "much",
        "many", "some", "same", "another", "through", "would", "could",
        "should", "around", "here", "there", "this", "these", "those",
        "their", "them", "into", "your", "from", "about", "very", "more",
        "his", "her", "hers", "him", "our", "ours", "my", "mine", "its",
        "than", "then", "when", "where", "while", "because", "every",
        "each", "both", "either", "neither", "other", "another",
        "after", "before", "during", "between", "across", "throughout",
        "under", "over", "towards", "toward",
    }
    low_value_keywords = {
        "fig", "try", "out", "not", "all", "new", "see", "write", "identify",
        "means", "called", "consider", "considered", "instead", "lead", "led",
        "followed", "follow", "caused", "cause", "incidents", "incident",
        "facts", "fact", "numbers", "number", "large", "small", "equal",
        "greater", "less", "next", "term", "sum", "pair", "pairs",
        "line", "lines", "point", "points", "meet", "likely", "extended",
        "formed", "form", "draw", "measure", "compare", "means",
    }
    measurement_words = {
        "cm", "mm", "km", "kg", "mg", "ml", "metre", "metres", "meter", "meters",
        "centimetre", "centimetres", "millimetre", "millimetres",
        "hour", "hours", "minute", "minutes", "second", "seconds",
        "year", "years", "day", "days",
    }
    number_words = {
        "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "hundred", "thousand", "million", "billion", "lakh", "crore",
        "first", "second", "third", "fourth", "fifth",
    }

    def normalize_keyword(word):
        return clean_title(word).lower().strip("- ")

    excluded = set()
    for term in exclude_terms or []:
        excluded.update(
            normalize_keyword(word)
            for word in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", str(term).lower())
            if word not in STOPWORDS
        )

    words = [normalize_keyword(word) for word in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", text)]
    counts = Counter()
    title_words = set()
    for term in exclude_terms or []:
        title_words.update(
            normalize_keyword(word)
            for word in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", str(term))
        )

    for word in words:
        if not word:
            continue
        if word in STOPWORDS or word in excluded or word in generic_keywords or word in measurement_words or word in number_words:
            continue
        if len(word) < 3:
            continue
        if re.search(r"\d", word):
            continue
        if word.endswith(("ing", "edly", "tions")) and len(word) > 10:
            continue
        if word in {"said", "asked", "told", "looked", "look", "comes", "come", "gets", "get", "buy", "bought", "take", "takes"}:
            continue
        if word in low_value_keywords:
            counts[word] += 0.25
            continue
        counts[word] += 1.0
        if word in title_words:
            counts[word] += 0.25

    ranked = []
    for word, score in counts.most_common():
        if any(word in existing or existing in word for existing in ranked):
            continue
        ranked.append(word)
        if len(ranked) == limit:
            break

    return ranked


def extract_math_concepts(text):
    operations = []
    formulas = []
    properties = []
    lower = text.lower()

    for term in sorted(MATH_OPERATION_TERMS):
        if term in lower:
            operations.append(term.title())

    for term in sorted(MATH_PROPERTY_TERMS):
        if term in lower:
            properties.append(term.title())

    formula_patterns = [
        r"\b(?:perimeter|area|volume)\s*=\s*[A-Za-z0-9\(\)\s+\-×÷*/]{2,30}",
        r"\b[A-Za-z]\s*=\s*[A-Za-z0-9\(\)\s+\-×÷*/]{1,20}",
        r"\b[A-Za-z0-9\(\)]+\s*=\s*[A-Za-z0-9\(\)\s+\-×÷*/]{1,20}",
    ]
    seen_formulas = set()

    def normalize_formula(expr):
        expr = re.sub(r"\s+", " ", expr).strip(" .,:;")
        return expr

    def is_valid_formula(expr):
        expr = normalize_formula(expr)
        lower_expr = expr.lower()
        if len(expr) < 5 or len(expr) > 40:
            return False
        if re.search(r"[.!?]", expr):
            return False
        if len(expr.split()) > 8:
            return False
        if lower_expr.startswith(("figure it out", "activity", "example")):
            return False
        if not any(symbol in expr for symbol in ["=", "+", "-", "×", "÷", "*", "/"]):
            return False
        if sum(ch.isdigit() for ch in expr) > 8:
            return False
        if re.search(r"\b(cm|mm|km|kg|hours?|years?|students?)\b", lower_expr):
            return False
        if re.fullmatch(r"[\d\s()+\-×÷*/.=]+", expr):
            return False
        if expr.count("=") > 1:
            return False
        if re.search(r"[A-Za-z]{12,}", expr):
            return False
        return True

    for pattern in formula_patterns:
        for match in re.finditer(pattern, text):
            formula = normalize_formula(clean_title(match.group(0)))
            if is_valid_formula(formula) and formula.lower() not in seen_formulas:
                formulas.append(formula)
                seen_formulas.add(formula.lower())

    return {
        "operations": operations[:6],
        "formulas": formulas[:4],
        "properties": properties[:6],
    }

def split_sentences(text):
    text = normalize_readable_text(text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    parts = re.split(r'(?<=[.!?])\s+', text)
    cleaned = []
    for part in parts:
        sentence = part.strip()
        if len(sentence) >= 40:
            cleaned.append(sentence)
    return cleaned


def keyword_set(text):
    words = re.findall(r"[A-Za-z][A-Za-z\-]{2,}", text.lower())
    return {
        word for word in words
        if word not in STOPWORDS and word not in GENERIC_TOPIC_WORDS
    }


def score_sentence_for_topic(sentence, topic_title, chapter_title=""):
    sentence_words = keyword_set(sentence)
    topic_words = keyword_set(topic_title)
    chapter_words = keyword_set(chapter_title)

    if not sentence_words:
        return 0

    score = 0
    score += 3 * len(sentence_words & topic_words)
    score += 1 * len(sentence_words & chapter_words)

    if any(word in sentence.lower() for word in topic_words):
        score += 2

    if len(sentence) > 220:
        score -= 1

    return score


def get_relevant_sentences(topic_title, section_text, chapter_title="", limit=4):
    sentences = split_sentences(section_text)
    ranked = []

    for sentence in sentences:
        score = score_sentence_for_topic(sentence, topic_title, chapter_title)
        if score > 0:
            ranked.append((score, sentence))

    ranked.sort(key=lambda item: item[0], reverse=True)

    selected = []
    seen = set()
    for _, sentence in ranked:
        key = sentence.lower()
        if key not in seen:
            selected.append(sentence)
            seen.add(key)
        if len(selected) == limit:
            break

    return selected


def save_chapter_notes(records, output_path="chapter_notes.json"):
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)


def get_chapters(contents_text, pages, subject_name):
    print("Using non-LLM chapter extraction...")

    print("Trying local contents parser...")
    chapters = parse_contents_page(contents_text)
    if chapters:
        print("Using local contents parser.")
        return chapters

    print("Falling back to body scan...")
    full_text = "\n".join(p["text"] for p in pages)
    chapters = fallback_body_scan(full_text)
    if chapters:
        print("Using body scan chapter extraction.")
        return chapters

    print("Falling back to synthetic page chunks...")
    return make_synthetic_chapters(pages, subject_name)


def extract_entities_relations(pdf_path, subject_name="Subject"):
    print(f"\n{'=' * 55}")
    print(f"Subject : {subject_name}")
    print(f"PDF     : {pdf_path}")
    print(f"{'=' * 55}\n")

    relations = []
    entities = {subject_name}
    chapter_notes = []

    pages = extract_pdf_pages(pdf_path)
    print(f"Pages: {len(pages)}")

    contents_text = get_contents_text(pages)
    chapters = get_chapters(contents_text, pages, subject_name)
    print(f"Chapters found: {len(chapters)}")

    for chapter in chapters:
        print(f"   Ch{chapter['number']}: {chapter['title'][:60]}")

    if not chapters:
        print("No chapters found.")
        return list(entities), relations

    for i, chapter in enumerate(chapters):
        ch_num = chapter["number"]
        ch_title = chapter["title"]
        next_num = chapters[i + 1]["number"] if i + 1 < len(chapters) else None
        next_title = chapters[i + 1]["title"] if i + 1 < len(chapters) else None

        print(f"\nProcessing {ch_title[:65]}")
        relations.append((subject_name, "HAS_CHAPTER", ch_title))
        entities.add(ch_title)

        ch_text = chapter.get("body") or get_chapter_body(
            pages,
            ch_num,
            next_num,
            ch_title,
            next_title,
            chapter.get("page_no"),
            chapters[i + 1].get("page_no") if i + 1 < len(chapters) else None,
     )
        if not ch_text:
            print("   No body text found")
            continue

        contents_topics = chapter.get("topics", []) or []

        topics = scan_body_for_topics(ch_text, ch_num, contents_topics)

        if len(topics) < 2:
            synthesized = synthesize_topics_from_paragraphs(ch_text, ch_num)
            topics = merge_topic_lists(topics, synthesized)

        topics = merge_topic_lists(contents_topics, topics)

        if len(topics) < 1:
            print("   Very few headings found, using fallback topic synthesis.")
            topics = synthesize_topics_from_paragraphs(ch_text, ch_num)

        print(f"   Topics found: {len(topics)}")


        topics = ensure_subtopics_for_topics(topics, ch_text, ch_num, ch_title)
        chapter_record = {
            "chapter": ch_title,
            "topics": []
        }

        for topic_index, topic in enumerate(topics):
            raw_topic_title = topic.get("title", "").strip()
            t_title = sanitize_topic_title(raw_topic_title)
            if not t_title or should_skip_hierarchy_title(t_title, chapter_title=ch_title):
                continue

            relations.append((ch_title, "HAS_TOPIC", t_title))
            entities.add(t_title)

            subtopics = topic.get("subtopics", []) or []
            llm_children = topic.get("children", []) or []
            topic_keywords = topic.get("keywords", []) or []
            next_title = topics[topic_index + 1].get("title") if topic_index + 1 < len(topics) else None
            topic_section = get_section_text(ch_text, t_title, next_title)
            topic_sentences = get_relevant_sentences(
                t_title,
                topic_section,
                chapter_title=ch_title,
                limit=4
            )

            topic_record = {
                "topic": t_title,
                "sentences": topic_sentences,
                "keywords": []
            }

            if llm_children:
                flatten_llm_children(t_title, llm_children, relations, entities, ch_title)

            if subtopics:
                for sub_index, sub in enumerate(subtopics):
                    raw_sub_title = sub.get("title", "").strip()
                    s_title = sanitize_topic_title(raw_sub_title)
                    if not s_title:
                        continue
                    if should_skip_hierarchy_title(s_title, parent_title=t_title, chapter_title=ch_title):
                        continue
                    relations.append((t_title, "HAS_SUBTOPIC", s_title))
                    entities.add(s_title)

                    next_sub = subtopics[sub_index + 1].get("title") if sub_index + 1 < len(subtopics) else None
                    sub_section = get_section_text(topic_section, s_title, next_sub)
                    keywords = sub.get("keywords", []) or extract_keywords(sub_section, exclude_terms=[t_title, s_title])
                    for kw in keywords:
                        kw = kw.strip()
                        if kw and len(kw) > 2 and not titles_too_similar(kw, s_title):
                            relations.append((s_title, "HAS_KEYWORD", kw))
                            entities.add(kw)
                    if is_math_context(subject_name, ch_title):
                        math_bits = extract_math_concepts(sub_section)
                        for item in math_bits["operations"]:
                            relations.append((s_title, "HAS_OPERATION", item))
                            entities.add(item)
                        for item in math_bits["formulas"]:
                            relations.append((s_title, "HAS_FORMULA", item))
                            entities.add(item)
                        for item in math_bits["properties"]:
                            relations.append((s_title, "HAS_PROPERTY", item))
                            entities.add(item)
            else:
                keywords = topic_keywords or extract_keywords(topic_section, exclude_terms=[t_title])
                topic_record["keywords"] = keywords[:6]
                chapter_record["topics"].append(topic_record)
                chapter_notes.append(chapter_record)
                for kw in keywords:
                    kw = kw.strip()
                    if kw and len(kw) > 2 and not titles_too_similar(kw, t_title):
                        relations.append((t_title, "HAS_KEYWORD", kw))
                        entities.add(kw)
                if is_math_context(subject_name, ch_title):
                    math_bits = extract_math_concepts(topic_section)
                    for item in math_bits["operations"]:
                        relations.append((t_title, "HAS_OPERATION", item))
                        entities.add(item)
                    for item in math_bits["formulas"]:
                        relations.append((t_title, "HAS_FORMULA", item))
                        entities.add(item)
                    for item in math_bits["properties"]:
                        relations.append((t_title, "HAS_PROPERTY", item))
                        entities.add(item)

    print(f"\n{'=' * 55}")
    print(f"Chapters  : {len([r for r in relations if r[1] == 'HAS_CHAPTER'])}")
    print(f"Topics    : {len([r for r in relations if r[1] == 'HAS_TOPIC'])}")
    print(f"SubTopics : {len([r for r in relations if r[1] == 'HAS_SUBTOPIC'])}")
    print(f"Keywords  : {len([r for r in relations if r[1] == 'HAS_KEYWORD'])}")
    print(f"Total     : {len(relations)} relations")
    save_chapter_notes(chapter_notes)

    return list(entities), relations
