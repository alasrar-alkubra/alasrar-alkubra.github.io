# -*- coding: utf-8 -*-
"""Pick a fallback picture for a story, or refuse and ask for the seal card.

A story's own photograph always wins, with a credit line. This matcher only
runs for stories that have no picture of their own.

    from match import Matcher
    m = Matcher("index.json")
    m.pick({"title": "...", "country": "Egypt", "place": "Alexandria",
            "tags": ["alexandria"], "section": "cities", "kind": "place"})

Returns {"action": "own-photo"} | {"action": "frame", "id": ...} | {"action": "seal-card", "why": ...}
"""
import json, os

EVENTS = ("crime", "accident", "attack", "match", "trial", "verdict", "election-night",
          "funeral", "protest", "clash", "explosion", "fire", "rescue")
THRESHOLD = 5


class Matcher:
    def __init__(self, path=None):
        path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.json")
        self.frames = json.load(open(path, encoding="utf-8"))["frames"]

    def pick(self, story, used=None):
        used = set(used or ())
        if story.get("own_photo"):
            return {"action": "own-photo"}
        kind = (story.get("kind") or "object").lower()
        if kind == "event" or set(story.get("tags", [])) & set(EVENTS):
            return {"action": "seal-card",
                    "why": "a specific event needs its own photograph, not a stand-in"}
        best, best_score, best_why = None, 0, ""
        for f in self.frames:
            if f["id"] in used:
                continue
            country = (story.get("country") or "").strip().lower()
            place = (story.get("place") or "").strip().lower()
            if country and f["country"] and f["country"].lower() != country:
                continue
            if place and not f["place"]:
                continue
            score, why = 0, []
            if place and f["place"] and f["place"].lower() == place:
                score += 5; why.append("place " + f["place"])
            if country and f["country"] and f["country"].lower() == country:
                score += 1
            hits = [t for t in story.get("tags", [])
                    if any(t.lower() == s.lower() or (" " + t.lower() + " ") in (" " + s.lower() + " ")
                           or (" " + s.lower() + " ") in (" " + t.lower() + " ") for s in f["subjects"])]
            score += min(len(hits) * 3, 6)
            if hits:
                why.append("subject " + "/".join(hits[:2]))
            if story.get("section") and f["section"] == story["section"]:
                score += 1
            if score > best_score:
                best, best_score, best_why = f, score, ", ".join(why)
        if best and best_score >= THRESHOLD:
            return {"action": "frame", "id": best["id"], "file": best["file"],
                    "score": best_score, "why": best_why}
        return {"action": "seal-card",
                "why": "no frame shows this story's own place or object (best score %d)" % best_score}


if __name__ == "__main__":
    m = Matcher()
    demo = [
        {"title": "احتجاجات في بلغراد", "country": "Serbia", "place": "Belgrade",
         "tags": ["belgrade", "politics"], "section": "politics", "kind": "place"},
        {"title": "تطوير كورنيش الإسكندرية", "country": "Egypt", "place": "Alexandria",
         "tags": ["alexandria", "corniche"], "section": "cities", "kind": "place"},
        {"title": "محطة رياح جديدة في الزعفرانة", "country": "Egypt",
         "tags": ["wind", "energy"], "section": "energy", "kind": "object"},
        {"title": "افتتاح محطة حاويات في بورسعيد", "country": "Egypt",
         "tags": ["port", "container"], "section": "ports", "kind": "object"},
        {"title": "مقتل شخص في مشاجرة بالجيزة", "country": "Egypt", "place": "Giza",
         "tags": ["crime"], "section": "crime", "kind": "event"},
        {"title": "حادث قطار في أسوان", "country": "Egypt", "tags": ["train", "accident"],
         "section": "transport", "kind": "event"},
        {"title": "الأهلي يفوز على الزمالك", "tags": ["football"], "section": "sport", "kind": "event"},
        {"title": "ارتفاع أسعار الذهب عالميا", "tags": ["gold", "prices"], "section": "economy", "kind": "object"},
        {"title": "خبر عاجل بلا صورة عن نهر النيل", "country": "Egypt", "tags": ["nile"], "section": "environment", "kind": "object"},
    ]
    for s in demo:
        r = m.pick(s)
        print("%-42s -> %-10s %s" % (s["title"], r["action"], r.get("id") or r.get("why")))
